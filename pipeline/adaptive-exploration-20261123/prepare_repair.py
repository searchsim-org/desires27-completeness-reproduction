"""Freeze fixed evidence pools for the repaired adaptive comparison on the cluster."""
from study_prompts import prompt as _prompt
import json
import os
from pathlib import Path
import random
import sqlite3
import sys

import score

ROOT = score.RUN.parent
OLD = ROOT.parent / "adaptive-exploration-20261123-v1"
SOCIETIES = ("fixed_society", "adaptive_society")
SINGLES = ("adaptive_single_qwen", "adaptive_single_mistral")


def cost(records):
    return {field: sum(r[field] for r in records) for field in ("input_tokens", "output_tokens")}


def observations(fold, cell, cap, phase):
    source = OLD if phase == "society" else ROOT
    db = source / f"generation-{fold:02d}.sqlite"
    index = score.load(source / f"index-{fold:02d}.remote.json")
    assert score.sha(db) == index["generation_sha256"]
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        events = {k: json.loads(v) for k, v in conn.execute('select id,payload from events')}

    for arm in SOCIETIES if phase == "society" else SINGLES:
        start = cell["initial"] if phase == "society" else [events[arm + ":initial:0"]]
        arm_index = index["arms"][arm]
        running = cost(start + [events["facets"], events[arm_index["initial_ledger"]]])
        followups = []
        for step in arm_index["turns"]:
            expense = cost([events[step["response"]], events[step["ledger_update"]]])
            if sum(running.values()) + sum(expense.values()) > cap:
                break
            running = {k: v + expense[k] for k, v in running.items()}
            followups.append(events[step["response"]]["text"])
        assert followups, (fold, arm, running, cap)
        yield arm, [r["text"] for r in start], followups, running


def main(phase):
    assert os.environ.get("SLURM_JOB_ID")
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    plan = score.load(ROOT / "plan.remote.json")
    assert not plan["reserved_questions_opened"]
    frame = score.load(score.FRAME)
    maps = score.load(score.MAPS)
    by_fold = {i: [r for r in frame["references"] if r["fold"] == i] for i in range(5)}
    pools = {}
    links = []
    for i, (cell, cap) in enumerate(zip(plan["cells"], plan["common_token_ceilings"])):
        assert cell["fold"] == i and len(by_fold[i]) > 0
        for arm, starts, turns, expenditure in observations(i, cell, cap, phase):
            group_ids = []
            for texts in (starts, turns):
                identity = score.digest([i, texts])
                group_ids.append(identity)
                if identity in pools:
                    continue
                cases = []
                for r in by_fold[i]:
                    assert r["issue"] == cell["issue"]
                    mapped = maps[r["id"]]
                    assert mapped["valid"] and not mapped["unresolved"]
                    cases.append({"id": score.digest([identity, r["id"]])[:24],
                                  "reference": r["reference"], "requirements": {
                                      str(k): v["t"] for k, v in enumerate(mapped["map"]["required"])}})
                pools[identity] = {"texts": texts, "cases": cases, "question": cell["question"]}
            links.append({"fold": i, "arm": arm, "initial": group_ids[0], "updates": group_ids[1],
                          "token_ceiling": cap, "turns": len(turns), **expenditure})

    identities = sorted(pools)
    random.Random(20261124).shuffle(identities)
    check = score.load(score.SCORE / "preflight-manifest.json")
    packets = dict(check["packets"])
    for i, k in enumerate(identities):
        label = f"{i:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        score.save(path, score.packet([pools[k]], rubric))
        packets[label] = {"sha256": score.sha(path), "pool": k,
                          "case_ids": [case["id"] for case in pools[k]["cases"]]}
    score.save(score.SCORE / "links.remote.json", links)
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)),
               "links_sha256": score.sha(score.SCORE / "links.remote.json"),
               "reserved_questions_opened": False})
    print(json.dumps({"phase": phase, "scoring_packets": len(identities), "arms": len(links)}))


if __name__ == "__main__":
    if sys.argv[1] not in ("society", "single"):
        raise ValueError("Expected society or single")
    main(sys.argv[1])
