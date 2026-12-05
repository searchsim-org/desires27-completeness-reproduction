"""Freeze and evaluate independent candidate-level entailment on pooled ArgKP labels."""
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import random
import sys

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.with_name("gap-argkp-20261129-v1") / "shared-task-source"
POOL_SIZES = (5, 10)
SEED = 2026113002
MAX_FALSE_FULL = 0.05
MIN_FULL_RECALL = 0.45
MODEL_COMMIT = "6c749ce3425cd33b46d187e45b92bbf96ee12ec7"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def terms(text):
    return set(re.findall(r"\w+", text.casefold()))


def freeze():
    frame = defaultdict(lambda: defaultdict(set))
    files = {}
    for split in ("train", "dev", "test"):
        paths = {key: ARCHIVE / f"{key}_{split}.csv" for key in ("arguments", "key_points", "labels")}
        files.update({p.name: digest(p) for p in paths.values()})
        args = {r["arg_id"]: r for r in read_csv(paths["arguments"])}
        keys = {r["key_point_id"]: r for r in read_csv(paths["key_points"])}
        for row in read_csv(paths["labels"]):
            a, r = args[row["arg_id"]], keys[row["key_point_id"]]
            label = int(float(row["label"]))
            if label in (0,1):
                assert a["topic"] == r["topic"] and a["stance"] == r["stance"]
                frame[r["topic"], r["stance"], r["key_point"]][label].add(a["argument"].strip())
    topics = sorted({key[0] for key in frame}, key=lambda q: sha256(f"{SEED}/{q}".encode()).digest())
    partitions = {q: "calibrate" if i < len(topics)//2 else "evaluate" for i,q in enumerate(topics)}
    rng = random.Random(SEED)
    rows = []
    for (topic, stance, key), classes in sorted(frame.items()):
        negatives = classes[0] - classes[1]
        positives = classes[1] - classes[0]
        if len(negatives) < max(POOL_SIZES) or not positives:
            continue
        query = terms(key)
        # Take difficult candidates that share argument vocabulary. Ties are deterministic.
        negatives = sorted(negatives, key=lambda a: (-len(query & terms(a)) / max(1,len(query | terms(a))), a))
        positive = rng.choice(sorted(positives))
        rows.append({"topic": topics.index(topic), "partition": partitions[topic], "target": key,
                     "positive": positive, "negative": negatives[:max(POOL_SIZES)]})
    assert len(topics) == 31 and sum(r["partition"]=="evaluate" for r in rows) >= 80
    plan = {"model_revision": MODEL_COMMIT, "code_sha256": digest(Path(__file__)), "source_sha256": files,
            "max_false_full": MAX_FALSE_FULL, "min_full_recall": MIN_FULL_RECALL,
            "sizes": POOL_SIZES, "pairs": rows}
    dest = ROOT / "plan.remote.json"
    with dest.open("x") as f:
        json.dump(plan, f)
    print(json.dumps({p: {"targets":len(group), "topics":len({r["topic"] for r in group})}
                      for p in ("calibrate","evaluate") if (group:=[r for r in rows if r["partition"]==p])}))


def counts(scores, threshold):
    return {"targets":len(scores),
            "full_true_positive":sum(pos >= threshold for _, pos, _ in scores),
            "full_false_positive":sum(neg >= threshold for _, _, neg in scores)}


def choose(scores):
    trials = sorted({1.1, *[s for _,pos,neg in scores for s in (pos,neg)]})
    eligible = [(counts(scores,t),t) for t in trials]
    return max((c["full_true_positive"], -c["full_false_positive"], -t)
               for c,t in eligible if c["full_false_positive"] <= MAX_FALSE_FULL*len(scores))[2] * -1


def report(rows):
    out = {}
    for size in POOL_SIZES:
        split = defaultdict(list)
        for row in rows:
            neg = row["negative_scores"][:size]
            split[row["partition"]].append((row["topic"], max(row["positive_score"], *neg[:-1]), max(neg)))
        calibration, evaluation = split["calibrate"], split["evaluate"]
        threshold = choose(calibration)
        c, e = counts(calibration,threshold), counts(evaluation,threshold)
        by_topic = defaultdict(list)
        for item in evaluation:
            by_topic[item[0]].append(item)
        rng = random.Random(SEED)
        samples = sorted(by_topic)
        boot = [counts([x for q in rng.choices(samples,k=len(samples)) for x in by_topic[q]], threshold)
                for _ in range(3000)]
        fp = sorted(x["full_false_positive"]/x["targets"] for x in boot)
        tp = sorted(x["full_true_positive"]/x["targets"] for x in boot)
        out[size] = {"threshold":threshold, "calibrate":c, "evaluate":e, "evaluation_topics":len(by_topic),
                     "false_full_95_bootstrap": [fp[75],fp[2924]],
                     "full_recall_95_bootstrap": [tp[75],tp[2924]],
                     "point_screen_passed":e["full_false_positive"]<= MAX_FALSE_FULL*e["targets"] and
                         e["full_true_positive"] >= MIN_FULL_RECALL*e["targets"]}
    return out


def run():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    path = ROOT/"plan.remote.json"
    plan = json.loads(path.read_text())
    assert plan["code_sha256"] == digest(Path(__file__))
    torch.set_num_threads(8)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    location = ROOT/"model"
    tok = AutoTokenizer.from_pretrained(location,local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(location,local_files_only=True).eval().to(device)
    entail, = (k for k,v in model.config.id2label.items() if v.lower()=="entailment")
    cases = [(text,row["target"]) for row in plan["pairs"] for text in [row["positive"], *row["negative"]]]
    scores = []
    for i in range(0,len(cases),64):
        group = cases[i:i+64]
        enc = tok([x[0] for x in group],[x[1] for x in group],padding=True,return_tensors="pt").to(device)
        assert enc.input_ids.shape[1] <= 512
        with torch.inference_mode():
            scores.extend(model(**enc).logits.softmax(-1)[:,entail].cpu().tolist())
    stride = max(POOL_SIZES)+1
    assert len(scores)==len(plan["pairs"])*stride
    rows = [{**row,"positive_score":scores[i*stride],"negative_scores":scores[i*stride+1:(i+1)*stride]}
            for i,row in enumerate(plan["pairs"])]
    data = {"model_revision":MODEL_COMMIT,"validation":report(rows),"pool_content":"same-stance lexical hard negatives",
            "replication_opened":False}
    (ROOT/"predictions.remote.json").write_text(json.dumps(rows))
    (ROOT/"aggregate.json").write_text(json.dumps(data,indent=2))
    print(json.dumps(data))


if __name__ == "__main__":
    {"freeze":freeze, "run":run}[sys.argv[1]]()
