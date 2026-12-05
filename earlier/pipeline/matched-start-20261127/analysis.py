"""Freeze scoring packets and reconcile paired shared-start recall."""
import argparse
from collections import defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

import run
import score

OLD = run.SOURCE / "scoring"
LINKS = score.SCORE / "links.remote.json"


def archived_grades():
    saved = score.load(OLD / "manifest.json")
    links = OLD / "links.remote.json"
    assert score.sha(links) == saved["links_sha256"]
    import_labels = {d["chunk_key"]: (label, d) for label, d in saved["packets"].items() if label != "check"}
    result = {}
    for item in score.load(links):
        if (item["family"], item["policy"], item["checkpoint"]) != ("qwen", "standpoint", 10):
            continue
        bank = []
        for key in item["chunk_keys"]:
            label, d = import_labels[key]
            grades = score.load(OLD / "responses" / (label + ".validated.remote.json"))["grades"]
            assert grades.keys() == set(d["case_ids"])
            bank.append(dict(zip(d["reference_ids"], (grades[c] for c in d["case_ids"]), strict=True)))
        result[item["fold"], item["repetition"]] = bank
    assert len(result) == 10
    return result


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    plan_path = run.RUN / "plan.remote.json"
    plan = score.load(plan_path)
    assert score.sha(Path(__file__)) == plan["analysis_sha256"]
    assert score.sha(Path(score.__file__)) == plan["scorer_sha256"]
    assert not plan["reserved_questions_opened"] and len(plan["cells"]) == 10
    frame = score.load(score.FRAME)
    maps = score.load(score.MAPS)
    pools = {}
    links = []

    def register(cell, refs, texts):
        key = score.digest([cell["fold"], texts])
        if key not in pools:
            cases = []
            for ref in refs:
                requirements = maps[ref["id"]]
                assert requirements["valid"] and not requirements["unresolved"]
                cases.append({"id": score.digest([key, ref["id"]])[:24], "reference": ref["reference"],
                              "requirements": {str(k): v["t"] for k, v in enumerate(requirements["map"]["required"])}})
            pools[key] = {"question": cell["question"], "texts": texts, "cases": cases, "references": [r["id"] for r in refs]}
        return key

    for shard, cell in enumerate(plan["cells"]):
        doc = score.load(run.RUN / f"pair-{shard:02d}.remote.json")
        assert doc["plan_sha256"] == score.sha(plan_path)
        assert (doc["fold"], doc["rep"]) == (cell["fold"], cell["rep"])
        refs = [r for r in frame["references"] if r["fold"] == cell["fold"]]
        assert refs and all(r["issue"] == cell["issue"] for r in refs)
        matched = min(len(d["turns"]) for d in doc["arms"].values())
        start_expense = {k: sum(d[k] for d in cell["starts"]) for k in ("input_tokens", "output_tokens")}
        for arm, detail in doc["arms"].items():
            assert sum(detail[k] for k in ("input_tokens", "output_tokens", "unused")) == plan["continuation_budget"]
            turns = [t["text"] for t in detail["turns"]]
            common_chunks = [turns[:1]] + [turns[i:min(i+10, matched)] for i in range(1, matched, 10)]
            excess_chunks = [turns[i:i+10] for i in range(matched, len(turns), 10)]
            common = [register(cell, refs, texts) for texts in common_chunks]
            excess = [register(cell, refs, texts) for texts in excess_chunks]
            links.append({"fold": cell["fold"], "rep": cell["rep"], "arm": arm,
                          "matched_chunks": common, "full_chunks": common + excess,
                          "turns": len(turns), "matched_turns": matched,
                          "start_expense": start_expense,
                          **{k:detail[k] for k in ("input_tokens", "output_tokens", "unused")}})
    keys = sorted(pools)
    random.Random(run.SEED).shuffle(keys)
    packets = {}
    for index, key in enumerate(keys):
        label = f"{index:03d}"
        group = pools[key]
        # Shuffle contributions to conceal chronology while preserving each witness.
        random.Random(score.digest([run.SEED, key])).shuffle(group["texts"])
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([group], rubric))
        packets[label] = {"sha256": score.sha(path), "key": key, "cases": len(group["cases"]),
                          "case_to_ref": {c["id"]: r for c, r in zip(group["cases"],
                                  group["references"], strict=True)}}
    score.save(LINKS, links)
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS),
               "reserved_questions_opened": False})
    print(score.json.dumps({"packets": len(packets), "arms": len(links)}))


def values(chunks, ref, accepted):
    grades = {row[ref] for row in chunks}
    return [True] if grades & accepted else [False, True] if "U" in grades else [False]


def contrast(start, joint, a, b, accepted):
    refs = start[0]
    assert all(row.keys() == refs.keys() for row in start+joint+a+b)
    ranges = []
    misses = 0
    hits_known_missing = [[], []]
    for ref in refs:
        start_states, both, left, right = (values(x, ref, accepted) for x in (start, joint, a, b))
        diffs = [(l-r)*(not s)*(not j) for s in start_states for j in both for l in left for r in right]
        ranges.append((min(diffs), max(diffs)))
        if start_states == [False]:
            misses += 1
            hits_known_missing[0].append(values(joint+a, ref, accepted))
            hits_known_missing[1].append(values(joint+b, ref, accepted))
    return {"difference_pp": [100 * sum(x[i] for x in ranges)/len(refs) for i in (0, 1)],
            "reference_count": len(refs), "known_missing": misses,
            "recovered_known_missing_pct": [
                [100 * sum(f(x) for x in arm)/misses for f in (min, max)] if misses else None
                for arm in hits_known_missing]}


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS)
    starts = archived_grades()
    banks = {}
    for label, p in manifest["packets"].items():
        d = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))
        assert d["grades"].keys() == p["case_to_ref"].keys()
        banks[p["key"]] = {p["case_to_ref"][c]: g for c, g in d["grades"].items()}
    arms = defaultdict(dict)
    for item in score.load(LINKS):
        arms[item["fold"], item["rep"]][item["arm"]] = item
    assert len(arms) == 10
    result = {}
    for checkpoint in ("full_chunks", "matched_chunks"):
        for name, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
            by_question = defaultdict(list)
            for (fold, rep), pair in sorted(arms.items()):
                left, right = (pair[arm][checkpoint] for arm in run.ARMS)
                shared = set(left) & set(right)
                assert shared
                a, b = ([banks[k] for k in arm if k not in shared] for arm in (left, right))
                joint = [banks[k] for k in sorted(shared)]
                by_question[fold].append({"rep": rep, **contrast(starts[fold, rep], joint, a, b, accepted)})
            rows = [{"fold": q, "replicates": d,
                     "difference_pp": [mean(r["difference_pp"][i] for r in d) for i in (0, 1)]}
                    for q, d in sorted(by_question.items())]
            result[checkpoint + ":" + name] = {
                "by_question": rows, "mean_pp": [mean(r["difference_pp"][i] for r in rows) for i in (0, 1)]}
    print(score.json.dumps({"comparisons": result,
          "expenditure": [{k:v for k,v in row.items() if not k.endswith("_chunks")} for row in score.load(LINKS)],
          "model": run.MODEL, "primary_judge": score.MODEL, "reserved_questions_opened": False}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("prepare", "aggregate"))
    {"prepare": prepare, "aggregate": aggregate}[parser.parse_args().operation]()
