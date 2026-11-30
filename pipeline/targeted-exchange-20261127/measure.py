"""Union full-position matches over common starts and paired continuations."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean
import random
import sys

import score
from run import SOURCE, PLAN, MODEL, ARMS, archive, total

PRIVATE = score.SCORE / "common-and-baseline.remote.json"
ANCHOR = "ten_independent"


def identity(c):
    return f"{c['fold']}:{c['rep']}"


def evidence(cell, arm):
    prefix = f"main-{MODEL}-{cell['fold']}-{cell['rep']}-{arm}"
    rows = [score.load(score.RUN / "generations" / f"{prefix}-{i:02d}.json") for i in range(5)]
    assert [r["slot"] for r in rows] == list(range(5))
    assert all(r["model"] == MODEL and r["thinking_tokens"] == 0 for r in rows)
    assert all(total(r) <= budget for r, budget in zip(rows, cell["slot_budgets"], strict=True))
    return rows


def prep():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    plan = score.load(PLAN)
    assert not plan["reserved_questions_opened"]
    ref_index = defaultdict(list)
    for ref in score.load(score.FRAME)["references"]:
        ref_index[ref["issue"]].append(ref)
    maps = score.load(score.MAPS)
    old_path = SOURCE / "scoring"
    old = score.load(old_path / "manifest.json")
    assert old["model"] == score.MODEL
    saved, pending = {}, []
    for cell in plan["cells"]:
        key = identity(cell)
        fold, rep = cell["fold"], cell["rep"]
        refs = ref_index[cell["issue"]]
        assert refs and all(r["fold"] == fold for r in refs)
        baseline = archive(fold, rep)
        assert [r["recipe"] for r in baseline] == cell["baseline_receipts"]
        def ref_cases():
            return [{"id": score.digest([key, r["id"]])[:24],
                     "reference": r["reference"], "requirements": {
                         str(i): part["t"] for i, part in enumerate(maps[r["id"]]["map"]["required"])}}
                    for r in refs]
        chunks = {}
        for label, meta in old["packets"].items():
            if meta.get("key") != f"main:{MODEL}:{fold}:{rep}:independent":
                continue
            f = old_path / "requests" / (label + ".json")
            assert score.sha(f) == meta["sha256"]
            group, = score.load(f)["groups"]
            texts = ["".join(x.values()) for x in group["source_answers"]]
            matched = [i for i, chunk in enumerate((baseline[:5], baseline[5:]))
                       if texts == [r["text"] for r in chunk]]
            assert len(matched) == 1 and matched[0] not in chunks
            cases = group["cases"]
            assert [(c["reference"], c["requirements"]) for c in cases] == [
                   (c["reference"], c["requirements"]) for c in ref_cases()]
            grades = score.load(old_path / "responses" / (label + ".validated.remote.json"))["grades"]
            assert grades.keys() == {c["id"] for c in cases}
            chunks[matched[0]] = [grades[c["id"]] for c in cases]
        assert set(chunks) == {0, 1}
        saved[key] = {"fold": fold, "repeat": rep, "start": chunks[0], "rest": chunks[1],
                      "baseline_input": sum(x["usage"]["input_tokens"] for x in baseline),
                      "baseline_output": sum(x["usage"]["output_tokens"] for x in baseline),
                      "start_input": sum(x["usage"]["input_tokens"] for x in baseline[:5]),
                      "start_output": sum(x["usage"]["output_tokens"] for x in baseline[:5])}
        for arm in ARMS:
            rows = evidence(cell, arm)
            cases = [{**r, "id": score.digest([arm, r["id"]])[:24]} for r in ref_cases()]
            pending.append((key, arm, cell["question"], rows, cases))
    random.Random(plan["seed"]).shuffle(pending)
    packets = {}
    for i, (key, arm, question, rows, cases) in enumerate(pending):
        label = f"{i:03d}"
        file = score.SCORE / "requests" / (label + ".json")
        pack = score.packet([{"texts": [r["text"] for r in rows], "cases": cases, "question": question}], rubric)
        if file.exists():
            assert score.load(file) == pack
        else:
            score.save(file, pack)
        totals = {field: sum(x["usage"][field] for x in rows) for field in ("input_tokens", "output_tokens")}
        packets[label] = {"sha256": score.sha(file), "key": key, "arm": arm, "cases": len(cases),
                          "case_ids": [r["id"] for r in cases], **totals}
    score.save(PRIVATE, saved)
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "source_baseline_sha256": score.sha(PRIVATE),
               "reserved_questions_opened": False})
    print(json.dumps({"paired_runs": len(saved), "new_scoring_packets": len(packets)}))


def union_size(start, updates, hits):
    return [sum(s in hits or a in hits for s,a in zip(start, updates, strict=True)),
            sum(s in hits | {"U"} or a in hits | {"U"} for s,a in zip(start, updates, strict=True))]


def paired(start, left, right, hits):
    bounds = [0, 0]
    for s, a, b in zip(start, left, right, strict=True):
        if s in hits:
            continue
        lo = int(a in hits) - int(b in hits | {"U"})
        hi = int(a in hits | {"U"}) - int(b in hits)
        bounds[0] += min(lo, 0) if s == "U" else lo
        bounds[1] += max(hi, 0) if s == "U" else hi
    return [100*n/len(start) for n in bounds]


def banks():
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(PRIVATE) == manifest["source_baseline_sha256"]
    records = score.load(PRIVATE)
    for row in records.values():
        row["arms"] = {ANCHOR: {"grades": row["rest"], "input_tokens": row["baseline_input"],
                               "output_tokens": row["baseline_output"]}}
    for label, desc in manifest["packets"].items():
        grades = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert grades.keys() == set(desc["case_ids"])
        row = records[desc["key"]]
        row["arms"][desc["arm"]] = {"grades": [grades[k] for k in desc["case_ids"]],
                                   "input_tokens": row["start_input"] + desc["input_tokens"],
                                   "output_tokens": row["start_output"] + desc["output_tokens"]}
    assert all(set(r["arms"]) == {ANCHOR, *ARMS} for r in records.values())
    return records


def summarize(records):
    plan = score.load(PLAN)
    summaries = []
    for left, right in plan["main_contrasts"]:
        qs = []
        for fold in range(5):
            pairs = [r for r in records.values() if r["fold"] == fold]
            assert len(pairs) == 2
            qs.append({"fold": fold, **{m: [mean(
                paired(r["start"], r["arms"][left]["grades"], r["arms"][right]["grades"], hits)[i]
                for r in pairs) for i in (0, 1)] for m,hits in (("full", {"F"}), ("full_or_partial", {"F", "P"}))}})
        summaries.append({"left": left, "right": right, "by_question": qs,
                          **{m: [mean(q[m][i] for q in qs) for i in (0, 1)]
                             for m in ("full", "full_or_partial")}})
    arms = {}
    for arm in (ANCHOR, *ARMS):
        pairs = []
        for r in records.values():
            s = r["start"]
            a = r["arms"][arm]
            f = a["grades"]
            assert len(s) == len(f) and len(s)
            pairs.append({"fold":r["fold"], "repeat":r["repeat"],
                          "input_tokens":a["input_tokens"], "output_tokens":a["output_tokens"],
                          "full_pct":[100*n/len(s) for n in union_size(s,f,{"F"})],
                          "new_full_pct":[100*sum(x in positive and y not in exclude for y,x in zip(s,f,strict=True))/len(s)
                                          for positive,exclude in (({"F"}, {"F","U"}), ({"F","U"},{"F"}))],
                          "new_full_positions":[sum(x in positive and y not in exclude for y,x in zip(s,f,strict=True))
                                                for positive,exclude in (({"F"}, {"F","U"}), ({"F","U"},{"F"}))]})
        arms[arm] = {"mean_input_tokens": mean(r["input_tokens"] for r in pairs),
                     "mean_output_tokens": mean(r["output_tokens"] for r in pairs),
                     "mean_full_pct": [mean(r["full_pct"][i] for r in pairs) for i in (0,1)],
                     "mean_new_full_positions": [mean(r["new_full_positions"][i] for r in pairs) for i in (0,1)],
                     "pairs": pairs}
    return {"questions": 5, "repeats": 2, "reserved_questions_opened": False, "judge": score.MODEL,
            "offline_calibration_tokens": plan["selection_calibration_tokens"], "contrasts": summaries, "arms": arms}


if __name__ == "__main__":
    {"prepare": prep, "aggregate": lambda: print(json.dumps(summarize(banks())))}[sys.argv[1]]()
