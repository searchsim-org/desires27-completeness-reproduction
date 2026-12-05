"""Audit atomic matching against a public ArgKP mirror, with paired hard negatives."""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

SEED = 2026112907
GOLD = score.SCORE / "gold.remote.json"


def prepare():
    import pyarrow.parquet as pq

    source = score.RUN / "argkp.parquet"
    targets = defaultdict(lambda: defaultdict(set))
    for row in pq.read_table(source).to_pylist():
        label = row["label"]
        if label in {0, 1}:
            targets[row["topic"], row["stance"], row["argument"]][label].add(row["key_point"])
    eligible = defaultdict(list)
    for (topic, stance, argument), labels in sorted(targets.items()):
        positive = labels[1] - labels[0]
        negative = labels[0] - labels[1]
        if positive and negative:
            eligible[topic].append((stance, argument, sorted(positive), sorted(negative)))
    rng = random.Random(SEED)
    groups, gold, packets = [], {}, {}
    for topic_index, (topic, examples) in enumerate(sorted(eligible.items())):
        for stance in (-1, 1):
            choices = [item for item in examples if item[0] == stance]
            if not choices:
                continue
            _, argument, positive, negative = rng.choice(choices)
            cases = []
            for label, ref in enumerate((rng.choice(negative), rng.choice(positive))):
                ident = score.digest([SEED, topic_index, stance, label])[:24]
                gold[ident] = {"label": label, "topic_index": topic_index}
                cases.append({"id": ident, "reference": ref, "requirements": {"0": ref}})
            rng.shuffle(cases)
            groups.append({"question": _prompt('gap-directed-20261129', 'argkp.44.39').format(format(topic, '')), "texts": [argument], "cases": cases})
    assert len(groups) >= 70
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    rng.shuffle(groups)
    for offset in range(0, len(groups), 10):
        name = f"{offset // 10:03d}"
        batch = groups[offset:offset + 10]
        path = score.SCORE / "requests" / f"{name}.json"
        score.save(path, score.packet(batch, rubric))
        packets[name] = {"sha256": score.sha(path), "cases": 2 * len(batch)}
    score.save(GOLD, gold)
    score.save(score.SCORE / "manifest.json", {
        "model": score.MODEL, "code_sha256": score.sha(Path(score.__file__)),
        "gold_sha256": score.sha(GOLD), "source_sha256": score.sha(source), "packets": packets,
        "reserved_questions_opened": False,
    })
    print(json.dumps({"cases": len(gold), "packets": len(packets), "topics": len(eligible)}))


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(GOLD) == manifest["gold_sha256"]
    gold = score.load(GOLD)
    observed = {}
    for name in manifest["packets"]:
        grades = score.load(score.SCORE / "responses" / f"{name}.validated.remote.json")["grades"]
        assert not observed.keys() & grades.keys()
        observed.update(grades)
    assert observed.keys() == gold.keys()
    table = defaultdict(Counter)
    for ident, grade in observed.items():
        table[gold[ident]["label"]][grade] += 1
    print(json.dumps({"cases": len(gold), "judge": score.MODEL, "counts": table,
                      "topics": len({x["topic_index"] for x in gold.values()}),
                      "source_sha256": manifest["source_sha256"], "reserved_questions_opened": False}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("operation", choices=("prepare", "aggregate"))
    {"prepare": prepare, "aggregate": aggregate}[cli.parse_args().operation]()
