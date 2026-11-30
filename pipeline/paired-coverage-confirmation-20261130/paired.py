"""Frozen paired packets with near-neighbor reference contrasts."""
from study_prompts import prompt as _prompt
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import re
import sys

import score

OLD = score.RUN.parent / "nli-calibration-20261130-v1" / "plan.remote.json"
ARCHIVE = score.RUN.parent / "gap-argkp-20261129-v1" / "shared-task-source"
LINKS = score.SCORE / "links.remote.json"
SEED = 2026113016
INSTRUCTIONS = (
    _prompt('paired-coverage-confirmation-20261130', 'paired.17.4')
)


def words(text):
    return set(re.findall(r"\w+", text.casefold()))


def overlap(left, right):
    return len(left & right) / max(1, len(left | right))


def neighbors(target, references, max_count=2):
    key = words(target)
    unique = set(references) - {target}
    return sorted(unique, key=lambda r:(-overlap(key, words(r)),r))[:max_count]


def paired_packet(pairs, rubric):
    items = [item for side in pairs for item in side]
    p = score.packet(items, rubric)
    for actual, item in zip(p["groups"],items,strict=True):
        actual["nearby_reference_positions"] = item["nearby"]
    p["instructions"] += " " + INSTRUCTIONS
    return p


def read_rows(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def official():
    result = defaultdict(lambda:defaultdict(set))
    for split in ("train","dev","test"):
        a = {r["arg_id"]:r for r in read_rows(ARCHIVE/f"arguments_{split}.csv")}
        k = {r["key_point_id"]:r for r in read_rows(ARCHIVE/f"key_points_{split}.csv")}
        for r in read_rows(ARCHIVE/f"labels_{split}.csv"):
            text = a[r["arg_id"]]
            target = k[r["key_point_id"]]
            assert text["topic"]==target["topic"] and text["stance"]==target["stance"]
            result[target["topic"],target["stance"],target["key_point"]][int(r["label"])].add(text["argument"])
    return result


def prepare_gold():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    data = official()
    rng = random.Random(SEED)
    old = score.load(OLD)
    prior = {r["target"]:{r["positive"],*r["negative"]} for r in old["pairs"]}
    # Keep all proposed reference targets, using a fresh positive and fresh negatives whenever available.
    pool = defaultdict(list)
    for topic,stance,key in data:
        pool[topic,stance].append(key)
    pairs, labels = [], {}
    for (topic,stance,key), vals in sorted(data.items()):
        pos = vals[1]-vals[0]
        neg = vals[0]-vals[1]
        if not pos or len(neg)<6:
            continue
        excluded = prior.get(key,set())
        novel_pos = pos-excluded
        novel_neg = neg-excluded
        negative = sorted(novel_neg if len(novel_neg)>=6 else neg,
                          key=lambda a:(-overlap(words(a),words(key)),a))[:6]
        positive = rng.choice(sorted(novel_pos or pos))
        decoys = neighbors(key,pool[topic,stance])
        for kind, swap in (("insert",positive),("placebo",negative[-1])):
            members = [negative[:5],[*negative[:4],swap]]
            pair_id = score.digest([SEED,topic,stance,key,kind])[:24]
            sides = []
            for i,texts in enumerate(members):
                order=list(range(5))
                rng.shuffle(order)
                cid = score.digest([pair_id,i])[:24]
                labels[cid] = {"topic":score.digest([topic])[:12], "pair":pair_id, "side":i,"kind":kind,
                    "expected":kind=="insert" and i==1,
                    "witness":order.index(4) if kind=="insert" and i==1 else None,
                    "fresh_positive":bool(novel_pos), "fresh_negatives":len(novel_neg)>=6}
                sides.append({"question":topic,"texts":[texts[j] for j in order],"nearby":decoys,
                              "cases":[{"id":cid,"reference":key,"requirements":{"0":key}}]})
            rng.shuffle(sides)
            pairs.append(sides)
    rng.shuffle(pairs)
    packets = {}
    for i in range(0,len(pairs),7):
        batch=pairs[i:i+7]
        label=f"{i//7:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,paired_packet(batch,rubric))
        packets[label]={"sha256":score.sha(path),"cases":2*len(batch)}
    score.save(LINKS,labels)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"links_sha256":score.sha(LINKS),
               "code_sha256":score.sha(Path(score.__file__)),"packets":packets})
    print(json.dumps({"targets":len(pairs)//2,"packets":len(packets),
                     "fresh_positive":sum(r["expected"] and r["fresh_positive"] for r in labels.values()),
                     "fresh_negative_groups":sum(r["expected"] and r["fresh_negatives"] for r in labels.values())}))


def aggregate_gold():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    manifest=score.load(score.SCORE/"manifest.json")
    assert manifest["links_sha256"]==score.sha(LINKS)
    labels=score.load(LINKS)
    rows={}
    for p,spec in manifest["packets"].items():
        pkg=score.SCORE/"requests"/f"{p}.json"
        assert score.sha(pkg)==spec["sha256"]
        direc=score.SCORE/"responses"
        votes=score.load(direc/f"{p}.validated.remote.json")["grades"]
        try:
            raw={g["id"]:g.get("w") for g in rubric.obj(score.load(direc/f"{p}.first.remote.json")["output"])["cases"]}
        except (KeyError,TypeError,ValueError):
            raw={}
            assert "F" not in votes.values()
        for group in score.load(pkg)["groups"]:
            item,=group["cases"]
            cid=item["id"]
            label=labels[cid]
            grade=votes[cid]
            verified=False
            if grade=="F" and label["expected"]:
                bounds=raw[cid]
                src=group["source_answers"][label["witness"]]
                verified=all(str(k) in src for k in bounds)
            rows[cid]=(grade,verified)
    assert rows.keys()==labels.keys()
    table=defaultdict(Counter)
    pairs=defaultdict(dict)
    for key,(grade,correct) in rows.items():
        r=labels[key]
        table[r["kind"],r["side"]][grade]+=1
        table[r["kind"],r["side"]]["correct_witness"]+=correct
        pairs[r["kind"],r["topic"],r["pair"]][r["side"]]=grade
    by_topic=defaultdict(list)
    for (kind,topic,_),arms in pairs.items():
        if kind=="placebo":
            values = [(0,1) if arms[s]=="U" else (int(arms[s]=="F"),)*2 for s in (0,1)]
            by_topic[topic].append((values[1][0]-values[0][1],values[1][1]-values[0][0]))
    placebo=[x for entries in by_topic.values() for x in entries]
    target_count=len(placebo)
    rng=random.Random(SEED)
    topics=sorted(by_topic)
    lo,hi=[],[]
    for _ in range(3000):
        sample=[e for t in rng.choices(topics,k=len(topics)) for e in by_topic[t]]
        lo.append(100*sum(e[0] for e in sample)/len(sample))
        hi.append(100*sum(e[1] for e in sample)/len(sample))
    placebo_pp=[100*sum(x[j] for x in placebo)/target_count for j in (0,1)]
    false_count=table["placebo",0]["F"]+table["placebo",1]["F"]
    correct_count=table["insert",1]["correct_witness"]
    allowed=(false_count+table["placebo",0]["U"]+table["placebo",1]["U"])<=.05*2*target_count and \
            correct_count>=.45*target_count and max(map(abs,placebo_pp))<2
    print(json.dumps({"targets":target_count,"topics":len(topics),"counts":{"/".join(map(str,k)):v
      for k,v in sorted(table.items())},"placebo_delta_pp":placebo_pp,
      "placebo_question_bootstrap_pp":[sorted(lo)[75],sorted(hi)[2924]],
      "preliminary_screen_passed":allowed,"model":score.MODEL,"replication_opened":False}))


if __name__=="__main__":
    {"prepare":prepare_gold,"aggregate":aggregate_gold}[sys.argv[1]]()
