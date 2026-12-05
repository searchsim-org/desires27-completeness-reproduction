"""Reconcile calibration examples against original shared-task CSV labels."""
from study_prompts import prompt as _prompt
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "shared-task-source"


def clean(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_json(path):
    return json.loads(path.read_text())


def main():
    known = defaultdict(set)
    test_topics = set()
    for split in ("train", "dev", "test"):
        args = {r["arg_id"]: r for r in rows(ARCHIVE / f"arguments_{split}.csv")}
        keys = {r["key_point_id"]: r for r in rows(ARCHIVE / f"key_points_{split}.csv")}
        if split == "test":
            test_topics.update(clean(x["topic"]) for x in args.values())
        for label in rows(ARCHIVE / f"labels_{split}.csv"):
            a, k = args[label["arg_id"]], keys[label["key_point_id"]]
            assert clean(a["topic"]) == clean(k["topic"])
            key = tuple(clean(x) for x in (a["topic"], k["key_point"], a["argument"]))
            known[key].add(int(float(label["label"])))

    results = {}
    for name in ("gap-argkp-20261129-v1", "gap-argkp-pool-20261129-v1"):
        work = ROOT.with_name(name) / "scoring"
        manifest = load_json(work / "manifest.json")
        gold = load_json(work / "gold.remote.json")
        category = defaultdict(Counter)
        by_prediction = Counter()
        for p in manifest["packets"]:
            pred = load_json(work / "responses" / f"{p}.validated.remote.json")["grades"]
            for group in load_json(work / "requests" / f"{p}.json")["groups"]:
                topic = clean(group["question"].removeprefix(_prompt('gap-directed-20261129', 'argkp_provenance.49.61')))
                for case in group["cases"]:
                    cid = case["id"]
                    label = gold[cid]["label"]
                    lookups = [known[topic, clean(case["reference"]), clean("".join(blocks.values()))]
                               for blocks in group["source_answers"]]
                    expected = {label}
                    if label == 1 and len(lookups) > 1:
                        status = "corroborated" if lookups.count({1}) == 1 and lookups.count({0}) == 4 else "incomplete"
                    else:
                        status = "corroborated" if all(x == expected for x in lookups) else "incomplete"
                    prefix = "test" if topic in test_topics else "train_dev"
                    category[label][prefix, status] += 1
                    by_prediction[label, status, pred[cid]] += 1
        results[name] = {"by_split": [[label, *k, v] for label, c in category.items() for k, v in sorted(c.items())],
                         "by_prediction": [[*k, v] for k, v in sorted(by_prediction.items())]}
    print(json.dumps({"keypoint_archive_revision": (ARCHIVE / "revision").read_text().strip(),
                      "exact_label_matches": results}, indent=2))


if __name__ == "__main__":
    main()
