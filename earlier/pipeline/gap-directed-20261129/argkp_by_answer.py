"""Measure false matches from candidate multiplicity with the same five-answer sets."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

import score

SOURCE = score.RUN.with_name("gap-argkp-pool-20261129-v1") / "scoring"
LINKS = score.SCORE / "reply-links.remote.json"
SEED = 2026112912


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    manifest = score.load(SOURCE / "manifest.json")
    groups, links, packets = [], {}, {}
    for label, spec in manifest["packets"].items():
        path = SOURCE / "requests" / f"{label}.json"
        assert score.sha(path) == spec["sha256"]
        for item in score.load(path)["groups"]:
            case, = item["cases"]
            for index, blocks in enumerate(item["source_answers"]):
                text = "".join(blocks.values())
                cid = score.digest([SEED, item["question"], case["reference"], text])[:24]
                if cid not in links:
                    links[cid] = []
                    groups.append({"question": item["question"], "texts": [text],
                                   "cases": [{**case, "id": cid}]})
                links[cid].append([case["id"], index])
    assert len(groups) == 492
    random.Random(SEED).shuffle(groups)
    for offset in range(0, len(groups), 20):
        label = f"{offset // 20:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        batch = groups[offset:offset + 20]
        score.save(path, score.packet(batch, rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(batch)}
    score.save(LINKS, links)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": packets,
                  "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS)})
    print(json.dumps({"independent_decisions": len(links), "packets": len(packets)}))


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS)
    links = score.load(LINKS)
    source_manifest = score.load(SOURCE / "manifest.json")
    gold_path = SOURCE / "gold.remote.json"
    assert source_manifest["gold_sha256"] == score.sha(gold_path)
    gold = score.load(gold_path)
    first, local, observed = {}, {}, {}
    for key in source_manifest["packets"]:
        first.update(score.load(SOURCE / "responses" / f"{key}.validated.remote.json")["grades"])
    for key in manifest["packets"]:
        local.update(score.load(score.SCORE / "responses" / f"{key}.validated.remote.json")["grades"])
    assert local.keys() == links.keys()
    for ident, targets in links.items():
        for target, idx in targets:
            observed.setdefault(target, {})[idx] = local[ident]
    assert observed.keys() == gold.keys() == first.keys()
    transitions = Counter()
    single_negative = Counter()
    for target, grades in observed.items():
        assert set(grades) == set(range(5))
        group = gold[target]["label"]
        ranked = next(g for g in ("F", "U", "P", "A") if g in grades.values())
        transitions[group, first[target], ranked] += 1
        if group == 0:
            single_negative.update(grades.values())
    print(json.dumps({"cases": len(local), "single_negatives": single_negative, "judge": score.MODEL,
                      "transitions": [[*k, v] for k, v in sorted(transitions.items())],
                      "reserved_questions_opened": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
