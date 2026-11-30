"""Estimate matching errors when human-labeled arguments are pooled."""
from study_prompts import prompt as _prompt
from collections import defaultdict
import json
from pathlib import Path
import random
import sys

import argkp
import score

SEED = 2026112909


def prepare():
    import pyarrow.parquet as pq

    source = score.RUN.with_name("gap-argkp-20261129-v1") / "argkp.parquet"
    targets = defaultdict(lambda: defaultdict(set))
    for row in pq.read_table(source).to_pylist():
        if row["label"] in (0, 1):
            targets[row["topic"], row["stance"], row["key_point"]][row["label"]].add(row["argument"])
    eligible = defaultdict(list)
    for (topic, stance, key), labels in sorted(targets.items()):
        positives = sorted(labels[1] - labels[0])
        negatives = sorted(labels[0] - labels[1])
        if positives and len(negatives) >= 5:
            eligible[topic, stance].append((key, positives, negatives))
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    rng = random.Random(SEED)
    topics = {q: i for i, q in enumerate(sorted({q for q, _ in eligible}))}
    groups, gold, packets = [], {}, {}
    for (topic, stance), choices in sorted(eligible.items()):
        key, positives, negatives = rng.choice(choices)
        absent = rng.sample(negatives, 5)
        present = [*absent[:4], rng.choice(positives)]
        rng.shuffle(present)
        for label, texts in enumerate((absent, present)):
            ident = score.digest([SEED, topics[topic], stance, label])[:24]
            gold[ident] = {"label": label, "topic_index": topics[topic]}
            groups.append({"question": _prompt('gap-directed-20261129', 'argkp_pool.43.39').format(format(topic, '')), "texts": texts,
                           "cases": [{"id": ident, "reference": key, "requirements": {"0": key}}]})
    assert len(groups) >= 120
    rng.shuffle(groups)
    for offset in range(0, len(groups), 10):
        name = f"{offset // 10:03d}"
        batch = groups[offset:offset + 10]
        path = score.SCORE / "requests" / f"{name}.json"
        score.save(path, score.packet(batch, rubric))
        packets[name] = {"sha256": score.sha(path), "cases": len(batch)}
    score.save(argkp.GOLD, gold)
    score.save(score.SCORE / "manifest.json", {
        "model": score.MODEL, "code_sha256": score.sha(Path(score.__file__)),
        "gold_sha256": score.sha(argkp.GOLD), "source_sha256": score.sha(source), "packets": packets,
        "reserved_questions_opened": False,
    })
    print(json.dumps({"sets": len(gold), "topics": len(topics), "packets": len(packets), "sources_per_set": 5}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": argkp.aggregate}[sys.argv[1]]()
