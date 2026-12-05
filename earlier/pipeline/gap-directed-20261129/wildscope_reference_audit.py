"""Audit whether each development summary has a witness in original comments."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

PARENT = score.RUN.parent
LINKS = score.SCORE / "links.remote.json"
SEED = 2026112917


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    plan = score.load(PARENT / "development" / "plan.remote.json")
    references = score.load(PARENT / "development-reference-provenance.remote.json")
    assert plan["sample_sha256"] == references["sample_sha256"] and not plan["replication_opened"]
    questions = {(row["domain"], row["id"]): row["question"] for row in plan["development"]}
    rng = random.Random(SEED)
    groups, meta, packets = [], {}, {}
    for item in references["references"]:
        domain, thread, cluster = item["key"]
        ref = item["reference_summary"]
        originals = sorted(item["originals"], key=lambda row: row["comment_id"])
        selected = rng.sample(originals, min(3, len(originals)))
        assert selected
        ident = score.digest([SEED, domain, thread, cluster])[:24]
        texts = [row["comment_body"] for row in selected]
        groups.append({"question": questions[domain, thread], "texts": texts,
                       "cases": [{"id": ident, "reference": ref, "requirements": {"0": ref}}]})
        meta[ident] = {"domain": domain, "sampled": len(selected), "total": len(originals)}
    rng.shuffle(groups)
    for offset in range(0, len(groups), 6):
        label = f"{offset // 6:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        batch = groups[offset:offset + 6]
        score.save(path, score.packet(batch, rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(batch)}
    score.save(LINKS, meta)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": packets,
                    "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS)})
    print(json.dumps({"reference_summaries": len(meta), "packets": len(packets)}))


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS)
    meta = score.load(LINKS)
    grades = {}
    for key in manifest["packets"]:
        decision = score.load(score.SCORE / "responses" / f"{key}.validated.remote.json")["grades"]
        assert not grades.keys() & decision.keys()
        grades.update(decision)
    assert grades.keys() == meta.keys()
    categories = defaultdict(Counter)
    for ident, label in grades.items():
        categories[meta[ident]["domain"]][label] += 1
    print(json.dumps({"reference_summaries": len(meta), "source_comments": sum(x["sampled"] for x in meta.values()),
                      "by_domain": categories, "model": score.MODEL, "replication_opened": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
