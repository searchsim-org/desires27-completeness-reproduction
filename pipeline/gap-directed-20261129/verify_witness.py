"""Blindly verify the individual answer nominated by the pooled scorer."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

SEED = 2026112911
SOURCE = score.RUN.with_name("gap-argkp-pool-20261129-v1") / "scoring"
LINKS = score.SCORE / "full-links.remote.json"


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    manifest = score.load(SOURCE / "manifest.json")
    groups, links, packets = [], {}, {}
    for label, spec in manifest["packets"].items():
        path = SOURCE / "requests" / f"{label}.json"
        assert score.sha(path) == spec["sha256"]
        graded = score.load(SOURCE / "responses" / f"{label}.validated.remote.json")["grades"]
        original = score.load(SOURCE / "responses" / f"{label}.first.remote.json")
        nominations = {case["id"]: case["w"] for case in rubric.obj(original["output"])["cases"]}
        for item in score.load(path)["groups"]:
            for case in item["cases"]:
                cid = case["id"]
                if graded[cid] != "F":
                    continue
                start, end = map(str, nominations[cid])
                witnesses = [b for b in item["source_answers"] if start in b and end in b]
                assert len(witnesses) == 1
                anon = score.digest([SEED, cid])[:24]
                links[anon] = cid
                groups.append({"question": item["question"], "texts": ["".join(witnesses[0].values())],
                               "cases": [{**case, "id": anon}]})
    assert len(groups) >= 30
    random.Random(SEED).shuffle(groups)
    for offset in range(0, len(groups), 8):
        label = f"{offset // 8:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        batch = groups[offset:offset + 8]
        score.save(path, score.packet(batch, rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(batch)}
    score.save(LINKS, links)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": packets,
        "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS)})
    print(json.dumps({"nominated_witnesses": len(links), "packets": len(packets)}))


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS)
    links = score.load(LINKS)
    original_manifest = score.load(SOURCE / "manifest.json")
    gold_path = SOURCE / "gold.remote.json"
    assert original_manifest["gold_sha256"] == score.sha(gold_path)
    gold = score.load(gold_path)
    observed = {}
    for label in manifest["packets"]:
        grades = score.load(score.SCORE / "responses" / f"{label}.validated.remote.json")["grades"]
        assert not observed.keys() & grades.keys()
        observed.update(grades)
    assert observed.keys() == links.keys()
    totals = Counter(x["label"] for x in gold.values())
    table = defaultdict(Counter)
    for cid, grade in observed.items():
        table[gold[links[cid]]["label"]][grade] += 1
    print(json.dumps({"nominated_witnesses": len(links), "judge": score.MODEL,
                      "original_set_counts": totals, "verification_counts": table,
                      "reserved_questions_opened": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
