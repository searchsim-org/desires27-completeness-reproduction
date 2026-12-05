"""Score updates alone and reuse the sealed initial assessments for exact unions."""
import json
import os
from pathlib import Path
import random
from shutil import copyfile
import sys

import score

ROOT = score.BASE / "rq-development-closure-v1/single-case-census-v1"
sys.path.insert(0, str(score.BASE / "rq-closure-code-v1"))
from analyze import key


def main():
    assert os.environ.get("SLURM_JOB_ID")
    assert score.load(ROOT / "summary.json")["complete"]
    plan = score.load(ROOT / "plan.remote.json")
    assert len(plan["generation"]["cells"]) == 15
    cells = []
    for item in plan["generation"]["cells"]:
        issue, roster = item["issue"], item["selector"]
        members = item["candidate_ids"]
        initial = [key("initial", issue, c) for c in members]
        cells.append((item, "initial", initial))
        for condition in ("private", "ordinary", "facilitated"):
            label = None if condition == "private" else roster
            updates = [key("update", issue, c, label, condition) for c in members]
            cells.append((item, condition, updates))
    assert len(cells) == 60
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    frame, maps = score.load(score.FRAME), score.load(score.MAPS)
    valid = {t["task_id"]: t["public"] for t in plan["tasks"]}
    random.Random(2026112304).shuffle(cells)
    _, preflight = score.get_packet("check")
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    packets, links, sizes = dict(preflight["packets"]), [], []
    previous = score.RUN.parent / "archive-rubric-v1/scoring"
    archived = score.load(previous / "manifest.json")
    for i, (cell, condition, keys) in enumerate(cells):
        q, fold, selector = (cell[x] for x in ("issue", "fold", "selector"))
        records = [plan["sources"][k] for k in keys]
        assert len(set(keys)) == len(keys) and len(records) in (10, 20)
        sources = [valid[r["task_id"]]["source"] for r in records]
        refs = [r for r in frame["references"] if r["issue"] == q]
        assert {r["reference_id"] for r in refs} == {r["id"] for r in plan["references"][q]["references"]}
        cases = []
        for r in refs:
            m = maps[r["id"]]
            assert m["valid"] and not m["unresolved"]
            case = score.digest(["archived-members", fold, selector, condition, r["id"]])[:24]
            cases.append({"id": case, "reference": r["reference"],
                          "requirements": {str(i): v["t"] for i, v in enumerate(m["map"]["required"])}})
        label = f"{i:03d}"
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([{"texts": sources, "cases": cases,
                                        "question": refs[0]["question"]}], rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(cases)}
        if condition == "initial":
            assert packets[label] == archived["packets"][label]
            for suffix in ("first.remote.json", "validated.remote.json"):
                name = label + "." + suffix
                copyfile(previous / "responses" / name, score.SCORE / "responses" / name)

        links.append({"packet": label, "fold": fold, "family": "archived_mixed",
                      "repetition": 0, "policy": selector, "checkpoint": condition,
                      "case_ids": [r["id"] for r in cases]})
        sizes.append({"packet": label, "input_tokens": sum(r["input_tokens"] for r in records),
                      "output_tokens": sum(r["output_tokens"] for r in records), "calls": len(records)})
    assert sum(p["cases"] for label, p in packets.items() if label != "check") == 3348
    link_file = score.SCORE / "links.remote.json"
    score.save(link_file, links)
    score.save(score.SCORE / "expenditure.json", sizes)
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(link_file),
               "archive_plan_sha256": score.sha(ROOT / "plan.remote.json"),
               "rubric_sha256": score.CRITERION_SHA, "reserved_questions_opened": False})
    print(json.dumps({"archived_groups": len(cells), "position_set_matches": 3348}))


if __name__ == "__main__":
    main()
