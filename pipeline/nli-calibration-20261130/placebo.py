"""Estimate spurious discovery when one hard negative replaces another."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

SOURCE = score.RUN.with_name("nli-calibration-20261130-v1")
ORIGINAL = score.RUN.with_name("nli-pooled-judge-20261130-v1")/"scoring"
LINKS = score.SCORE/"links.remote.json"


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    plan = score.load(SOURCE/"plan.remote.json")
    rubric = load_rubric()
    rng = random.Random(2026113007)
    groups, links, packets = [], {}, {}
    for i,r in enumerate(plan["pairs"]):
        if r["partition"]!="evaluate":
            continue
        texts=[*r["negative"][:4],r["negative"][5]]
        rng.shuffle(texts)
        ident=score.digest(["negative-swap",i])[:24]
        old=score.digest(["pooled-nli",i,0])[:24]
        links[ident]={"topic":r["topic"],"original":old}
        groups.append({"question":"Does an argument express the stated reference claim?",
                       "texts":texts,"cases":[{"id":ident,"reference":r["target"],
                                             "requirements":{"0":r["target"]}}]})
    rng.shuffle(groups)
    for i in range(0,len(groups),8):
        batch=groups[i:i+8]
        label=f"{i//8:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet(batch,rubric))
        packets[label]={"sha256":score.sha(path),"cases":len(batch)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"links_sha256":score.sha(LINKS),
               "code_sha256":score.sha(Path(score.__file__)),"packets":packets})
    print(json.dumps({"pairs":len(links),"packets":len(packets)}))


def grades(location,manifest):
    result={}
    for name in manifest["packets"]:
        decisions=score.load(location/"responses"/f"{name}.validated.remote.json")["grades"]
        assert not (result.keys() & decisions.keys())
        result.update(decisions)
    return result


def aggregate():
    manifest=score.load(score.SCORE/"manifest.json")
    assert manifest["links_sha256"]==score.sha(LINKS)
    links=score.load(LINKS)
    previous=grades(ORIGINAL,score.load(ORIGINAL/"manifest.json"))
    swapped=grades(score.SCORE,manifest)
    assert links.keys()==swapped.keys()
    kinds=Counter()
    topics=defaultdict(list)
    for cid,v in swapped.items():
        original=previous[links[cid]["original"]]
        kinds[original,v]+=1
        if "U" not in (original,v):
            topics[links[cid]["topic"]].append(int(v=="F")-int(original=="F"))
    assert sum(map(len,topics.values()))==len(links)
    qs=sorted(topics)
    rng=random.Random(2026113007)
    distribution=[]
    for _ in range(3000):
        rows=[d for q in rng.choices(qs,k=len(qs)) for d in topics[q]]
        distribution.append(100*sum(rows)/len(rows))
    distribution.sort()
    print(json.dumps({"pairs":len(links),"topic_count":len(qs),
         "transitions":[[*k,v] for k,v in sorted(kinds.items())],
         "swapped_minus_original_full_pp":100*sum(sum(t) for t in topics.values())/len(links),
         "paired_question_bootstrap_pp":[distribution[75],distribution[2924]]}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()
