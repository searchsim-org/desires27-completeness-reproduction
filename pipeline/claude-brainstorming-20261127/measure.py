"""Score the Claude extension with the archived rubric and export comparisons only."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean
import sys

import score
from run import ARCHIVE_WORDS, MAIN_ARMS, MODEL, RATES, PLAN


def records(section, model, fold, rep, arm):
    pattern = f"{section}-{model}-{fold}-{rep}-{arm}-*.json"
    result = [score.load(p) for p in sorted((score.RUN / "generations").glob(pattern))]
    assert result and all(row["model"] == model and row["slot"] == i for i, row in enumerate(result))
    return result


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    sys.path.insert(0, str(score.BASE / "brainstorming-family-20261124-v1"))
    # The archived visible-300 stage need not carry its local helper; use the
    # copied version of the original prefix function next to this script.
    from visible_budget import prefix

    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    plan = score.load(PLAN)
    assert not plan["reserved_questions_opened"]
    refs_by_issue = defaultdict(list)
    for ref in score.load(score.FRAME)["references"]:
        refs_by_issue[ref["issue"]].append(ref)
    maps = score.load(score.MAPS)

    rows, costs, empty_chunks = [], {}, defaultdict(list)
    for section in ("main", "archive"):
        for cell in plan[section]:
            fold = cell["fold"]
            refs = refs_by_issue[cell["issue"]]
            assert refs and all(ref["fold"] == fold for ref in refs)
            for model in (MODEL,) if section == "main" else RATES:
                for rep in (1, 2) if section == "main" else (0,):
                    for arm in MAIN_ARMS if section == "main" else ("sequential",):
                        key = f"{section}:{model}:{fold}:{rep}:{arm}"
                        prefix_name = plan.get("main_file_prefix", section) if section == "main" else section
                        bank = records(prefix_name, model, fold, rep, arm)
                        texts = [r["text"] for r in bank]
                        costs[key] = {k: sum(r["usage"][k] for r in bank)
                                      for k in ("input_tokens", "output_tokens")} | {
                            "thinking_tokens": sum(r["thinking_tokens"] for r in bank),
                            "cap_hits": sum(r["stop_reason"] == "max_tokens" for r in bank),
                            "turns": len(bank), "visible_words": sum(len(t.split()) for t in texts),
                        }
                        if section == "main":
                            assert len(bank) == 10
                            if not plan.get("adaptive_thinking"):
                                assert all(t.strip() for t in texts) and costs[key]["thinking_tokens"] == 0
                            chunks = [texts[:5], texts[5:]]
                        else:
                            texts, words = prefix(bank, ARCHIVE_WORDS)
                            if words != ARCHIVE_WORDS:
                                costs[key]["eligible"] = False
                                continue
                            chunks = [texts]
                        costs[key]["eligible"] = True
                        for index, chunk in enumerate(chunks):
                            if plan.get("adaptive_thinking") and not any(t.strip() for t in chunk):
                                empty_chunks[key].append(len(refs))
                                continue
                            cases = []
                            for r in refs:
                                m = maps[r["id"]]
                                assert m["valid"] and not m["unresolved"]
                                cases.append({"id": score.digest([key, index, r["id"]])[:24],
                                              "reference": r["reference"], "requirements": {
                                    str(j): req["t"] for j, req in enumerate(m["map"]["required"])}})
                            rows.append((key, chunk, cases, cell["question"]))

    import random
    random.Random(20261127).shuffle(rows)
    packets = {}
    for i, (key, texts, cases, question) in enumerate(rows):
        label = f"{i:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        packet = score.packet([{"texts": texts, "cases": cases, "question": question}], rubric)
        if path.exists():
            assert score.load(path) == packet
        else:
            score.save(path, packet)
        packets[label] = {"sha256": score.sha(path), "key": key, "case_ids": [r["id"] for r in cases],
                          "cases": len(cases)}
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "empty_chunks": dict(empty_chunks),
               "code_sha256": score.sha(Path(score.__file__)), "reserved_questions_opened": False})
    score.save(score.RUN / "expenditure.json", costs)
    print(json.dumps({"packets": len(packets), "archive_eligible": sum(k.startswith("archive") and v["eligible"] for k,v in costs.items())}))


def recall(chunks, accepted):
    known = possible = 0
    for grades in zip(*chunks, strict=True):
        hits = set(grades)
        known += bool(hits & accepted)
        possible += bool(hits & (accepted | {"U"}))
    n = len(chunks[0])
    return [100 * known / n, 100 * possible / n]


def difference(a, b):
    return [a[0]-b[1], a[1]-b[0]]


def average(pairs):
    return [mean(r[k] for r in pairs) for k in (0, 1)]


def aggregate():
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    manifest = score.load(score.SCORE / "manifest.json")
    packets = manifest["packets"]
    costs = score.load(score.RUN / "expenditure.json")
    grades = defaultdict(list)
    for key, sizes in manifest.get("empty_chunks", {}).items():
        grades[key].extend(["A"] * n for n in sizes)
    archive_index = {}
    if RATES:
        archived = score.load(score.BASE / "brainstorming-family-20261124-v1" /
                              "visible-300" / "frontier-brainstorming-aggregate.json")
        assert archived["judge"] == score.MODEL and archived["visible_word_checkpoint"] == ARCHIVE_WORDS
        assert not archived["reserved_questions_opened"]
        archive_index = {(r["model"], r["fold"], r["arm"]): r for r in archived["rows"]}
    for label, packet in packets.items():
        record = score.load(score.SCORE / "responses" / f"{label}.validated.remote.json")
        assert record["grades"].keys() == set(packet["case_ids"])
        grades[packet["key"]].append([record["grades"][c] for c in packet["case_ids"]])
    events = {}
    for key, chunks in grades.items():
        assert len(chunks) == (2 if key.startswith("main") else 1)
        assert len({len(arr) for arr in chunks}) == 1
        events[key] = {"full": recall(chunks, {"F"}), "full_or_partial": recall(chunks, {"F", "P"}),
                       "references": len(chunks[0]), **costs[key]}
    main = []
    for fold in range(5):
        for rep in (1, 2):
            arms = {arm: events[f"main:{MODEL}:{fold}:{rep}:{arm}"] for arm in MAIN_ARMS}
            assert len({v["references"] for v in arms.values()}) == 1
            main.append({"fold": fold, "repetition": rep, **arms,
                         **{k+"_advantage_pp": difference(arms["independent"][k], arms["sequential"][k])
                            for k in ("full", "full_or_partial")}})
    archive = {}
    for model in RATES:
        values = []
        for fold in (0, 1):
            key = f"archive:{model}:{fold}:0:sequential"
            if key not in events:
                values.append({"fold": fold, "eligible": False, "expenditure": costs[key]})
                continue
            row = events[key]
            baseline = archive_index[model, fold, "independent"]
            assert baseline["reference_count"] == row["references"]
            values.append({"fold": fold, "eligible": True, "sequential": row,
                           **{k+"_advantage_pp": difference(baseline[k], row[k])
                              for k in ("full", "full_or_partial")}})
        archive[model] = {"by_question": values}
        if all(r["eligible"] for r in values):
            archive[model].update({k+"_advantage_pp": average([r[k+"_advantage_pp"] for r in values])
                                   for k in ("full", "full_or_partial")})
    totals = {arm: {k: average([r[arm][k] for r in main]) for k in ("full", "full_or_partial")}
              | {k: mean(r[arm][k] for r in main)
                 for k in ("input_tokens", "output_tokens", "thinking_tokens", "visible_words")}
              for arm in MAIN_ARMS}
    print(json.dumps({"table1": {"model": MODEL, "by_pair": main, "means": totals,
                                "full_advantage_pp": average([r["full_advantage_pp"] for r in main]),
                                "full_or_partial_advantage_pp": average([r["full_or_partial_advantage_pp"] for r in main]),
                                "all_pairs_generated_2560_each": all(r[a]["output_tokens"] == 2560
                                                                        for r in main for a in MAIN_ARMS)},
                      "table2": archive, "judge": score.MODEL, "reserved_questions_opened": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
