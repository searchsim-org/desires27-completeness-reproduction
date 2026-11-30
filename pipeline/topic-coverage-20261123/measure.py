"""Prepare blinded topic-level scoring packets and aggregate the frozen comparison."""
from study_prompts import prompt as _prompt
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import sqlite3
from statistics import mean
import sys

import score

RUN, SCORE = score.RUN, score.SCORE
STRICT = {"F"}
SUBSTANTIVE = {"F", "P"}


def records():
    plan = score.load(RUN / "plan.remote.json")
    bank = defaultdict(list)
    for shard in range(10):
        receipt = score.load(RUN / f"generation-{shard:02d}-receipt.json")
        dbpath = RUN / f"generation-{shard:02d}.sqlite"
        assert receipt["physical_calls"] == 102 and score.sha(dbpath) == receipt["database_sha256"]
        with sqlite3.connect("file:" + str(dbpath) + "?mode=ro", uri=True) as conn:
            for (payload,) in conn.execute('select payload from events'):
                e = json.loads(payload)
                assert (e["fold"], e["family"], e["issue"]) == tuple(
                    plan["cells"][shard][field] for field in ("fold", "family", "issue"))
                assert e["references_used"] is False
                bank[e["fold"], e["family"], e["rep"], e["policy"]].append(e)
    for group in bank.values():
        group.sort(key=lambda e: e["sequence"])
    return plan, bank


def prepare():
    assert os.environ.get("SLURM_JOB_ID")
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    plan, bank = records()
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    frame, maps = score.load(score.FRAME), score.load(score.MAPS)
    groups = []
    for (q, family, rep, policy), outputs in sorted(bank.items()):
        checkpoints = (10,) if policy == "single_call" else (5, 10, 20) if policy == "single_sequence" else (5, 10)
        for k in checkpoints:
            groups.append((q, family, rep, policy, k, outputs[:k]))
    # Role-only answers have identical role information and no family-specific names.
    # The counterbalanced assignments use every profile slot once per family.
    rng = random.Random(2026112303)
    allocations = {q: set(rng.sample(range(10), 5)) for q in range(5)}
    for q, selection in allocations.items():
        for rep in (1, 2):
            qa, mb = (bank[q, fam, rep, "role_only"] for fam in ("qwen", "mistral"))
            for j in (0, 1):
                chosen = [qa[i] if ((i in selection) == (j == 0)) else mb[i] for i in range(10)]
                groups.append((q, "mixed", rep, f"role_only_mix_{j}", 10, chosen))
    assert len(groups) == 220
    _, preflight = score.get_packet("check")
    assert score.load(SCORE / "measurement-preflight.json")["passed"]
    packets, links, sizes = dict(preflight["packets"]), [], []
    chunks = {}
    for q, family, rep, policy, k, outputs in groups:
        buckets = defaultdict(list)
        for e in outputs:
            seq = e["sequence"]
            other = (seq in allocations[q], e["family"]) if policy.startswith("role_only") else ()
            buckets[(seq // 5, other)].append(e)
        keys = []
        for items in buckets.values():
            identity = score.digest([e["recipe"] for e in items])
            keys.append(identity)
            chunks.setdefault(identity, items)
        links.append({"fold": q, "family": family, "repetition": rep, "policy": policy,
                      "checkpoint": k, "chunk_keys": keys})
        sizes.append({"input_tokens": sum(e["input_tokens"] for e in outputs),
                      "output_tokens": sum(e["output_tokens"] for e in outputs),
                      "output_allowance": sum(e["cap"] for e in outputs), "calls": len(outputs)})

    order = sorted(chunks)
    rng.shuffle(order)
    assert len(order) < 1000
    for index, identity in enumerate(order):
        texts = chunks[identity]
        issue = texts[0]["issue"]
        assert all(t["issue"] == issue for t in texts)
        ref = [r for r in frame["references"] if r["issue"] == issue]
        cases = []
        label = f"{index:03d}"
        for r in ref:
            m = maps[r["id"]]
            assert m["valid"] and not m["unresolved"]
            cases.append({"id": score.digest([identity, r["id"]])[:24], "reference": r["reference"],
                          "requirements": {str(i): v["t"] for i, v in enumerate(m["map"]["required"])}})
        path = SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([{"texts": [e["text"] for e in texts], "cases": cases,
                                     "question": ref[0]["question"]}], rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(cases), "chunk_key": identity,
                          "case_ids": [r["id"] for r in cases],
                          "reference_ids": [r["reference_id"] for r in ref]}
    link_file = SCORE / "links.remote.json"
    score.save(link_file, links)
    score.save(SCORE / "expenditure.json", sizes)
    score.save(SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
                                        "code_sha256": score.sha(Path(score.__file__)),
                                        "links_sha256": score.sha(link_file),
                                        "logical_cells": len(links),
                                        "rubric_sha256": score.CRITERION_SHA,
                                        "pool_method": "union of fixed disjoint chunks"})
    print(json.dumps({"period": "development", "packets": len(order), "logical_cells": len(links)}))


def aggregate():
    p = SCORE / "links.remote.json"
    manifest = score.load(SCORE / "manifest.json")
    assert score.sha(p) == manifest["links_sha256"]
    rows = score.load(p)
    sizes = score.load(SCORE / "expenditure.json")
    grades = {}
    for label, detail in manifest["packets"].items():
        if label == "check":
            continue
        g = score.load(SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert set(detail["case_ids"]) == g.keys()
        grades[detail["chunk_key"]] = {ref: g[case]
                                      for ref, case in zip(detail["reference_ids"], detail["case_ids"])}
    summary = []
    for r, cost in zip(rows, sizes):
        chunks = [grades[k] for k in r["chunk_keys"]]
        ids = sorted(chunks[0])
        assert all(ch.keys() == set(ids) for ch in chunks)
        metrics = {}
        for key, hits in (("full_positions", STRICT), ("full_or_partial_positions", SUBSTANTIVE)):
            definite = sum(any(ch[i] in hits for ch in chunks) for i in ids)
            possible = sum(any(ch[i] in hits | {"U"} for ch in chunks) for i in ids)
            metrics[key] = [100 * definite / len(ids), 100 * possible / len(ids)]
        meta = {key: val for key, val in r.items() if key != "chunk_keys"}
        summary.append({**meta, **metrics, **cost, "reference_count": len(ids)})
    assert len(summary) == len(rows) == len(sizes) == 220
    score.save(RUN / "topic-matrix-aggregate.json", {"cells": summary, "judges": 1,
               "judge_model": score.MODEL, "development_questions": 5,
               "reserved_questions_opened": False, "paid_experiment_api_calls": 0})
    print(json.dumps({"complete": True, "cells": len(summary)}))


if __name__ == "__main__":
    op, = sys.argv[1:]
    {"prepare": prepare, "aggregate": aggregate}[op]()
