"""Compare GPT-6.2-Sol exploration at the original 300-word checkpoint."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys

import score
from visible_budget import prefix

ARMS = ("independent", "single", "sequential")
WORDS = 300
PRIOR = score.RUN.parent / "gpt-brainstorming-20261127-v1"


def reused_questions(plan):
    if len(plan["cells"]) == 2:
        return {}
    reference = score.load(PRIOR / "generation-plan.remote.json")
    assert reference["cells"] == plan["cells"][:2] and reference["model"] == plan["model"]
    for item in (PRIOR / "generations").glob("*.json"):
        assert score.sha(item) == score.sha(score.RUN / "generations" / item.name)
    result = json.loads(subprocess.check_output([sys.executable, str(PRIOR / "measure.py"), "aggregate"]))
    assert result["judge"] == score.MODEL and result["visible_words"] == WORDS
    assert not result["reserved_questions_opened"]
    return {int(k): row for k, row in result["rows"].items()}


def inputs():
    plan = score.load(score.RUN / "generation-plan.remote.json")
    assert not plan["reserved_questions_opened"] and plan["model"] == "gpt-6.2-sol"
    for cell in plan["cells"]:
        for arm in ARMS:
            records = []
            for slot in range(1 if arm == "single" else 10):
                path = score.RUN / "generations" / f'{cell["fold"]}-{arm}-{slot}.json'
                if not path.exists():
                    break
                record = score.load(path)
                assert record["model"] == plan["model"]
                records.append(record)
            texts, words = prefix(records, WORDS)
            assert words == WORDS, (cell["fold"], arm, words)
            yield cell, arm, texts, len(records)


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    refs_by_issue = defaultdict(list)
    for ref in score.load(score.FRAME)["references"]:
        refs_by_issue[ref["issue"]].append(ref)
    maps = score.load(score.MAPS)
    groups = list(inputs())
    plan = score.load(score.RUN / "generation-plan.remote.json")
    assert len(groups) == len(ARMS) * len(plan["cells"])
    reused = reused_questions(plan)
    groups = [group for group in groups if group[0]["fold"] not in reused]
    random.Random(20261127).shuffle(groups)
    packets = {}
    for i, (cell, arm, texts, calls) in enumerate(groups):
        label = f"{i:03d}"
        cases = []
        for ref in refs_by_issue[cell["issue"]]:
            m = maps[ref["id"]]
            assert m["valid"] and not m["unresolved"]
            cases.append({"id": score.digest([cell["fold"], arm, ref["id"]])[:24],
                          "reference": ref["reference"], "requirements": {
                              str(i): req["t"] for i, req in enumerate(m["map"]["required"])}})
        assert cases
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([{"texts": texts, "cases": cases, "question": cell["question"]}], rubric))
        packets[label] = {"sha256": score.sha(path), "fold": cell["fold"], "arm": arm, "calls": calls,
                          "case_ids": [c["id"] for c in cases], "cases": len(cases)}
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "reserved_questions_opened": False})
    print(json.dumps({"packets": len(packets), "words": WORDS}))


def aggregate():
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    meta = score.load(score.SCORE / "manifest.json")
    plan = score.load(score.RUN / "generation-plan.remote.json")
    rows = defaultdict(dict)
    rows.update(reused_questions(plan))
    for label, p in meta["packets"].items():
        grades = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert grades.keys() == set(p["case_ids"])
        n, c = len(grades), Counter(grades.values())
        rows[p["fold"]][p["arm"]] = {
            "full": [100*c["F"]/n, 100*(c["F"]+c["U"])/n],
            "full_or_partial": [100*(c["F"]+c["P"])/n, 100*(c["F"]+c["P"]+c["U"])/n],
            "calls": p["calls"], "n_references": n}
    assert set(rows) == {c["fold"] for c in plan["cells"]} and all(set(x) == set(ARMS) for x in rows.values())
    differences = {}
    for arm in ("single", "sequential"):
        differences[arm] = {m: [mean(row["independent"][m][i] - row[arm][m][1-i]
                                      for row in rows.values()) for i in (0, 1)]
                           for m in ("full", "full_or_partial")}
    print(json.dumps({"model": "gpt-6.2-sol", "judge": score.MODEL, "visible_words": WORDS,
                      "rows": rows, "independent_minus_control_pp": differences,
                      "reserved_questions_opened": False, "provider_tokens_available": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
