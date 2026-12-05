"""Review paired full-position differences with a second blinded model."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

import live
import paired
import score

STAGE = "replication" if "-confirm-" in score.RUN.name else "development"
NAME = "confirmation" if STAGE == "replication" else "development"
SRC = score.RUN.with_name(f"paired-coverage-{NAME}-20261130-v1")
LINKS = score.SCORE/"audit.remote.json"


def readings():
    raw,spend=live.read(SRC)
    if STAGE=="development":
        return raw,raw,spend
    from verify_live import FROZEN, filter_votes

    receipt=score.load(SRC/"scoring"/"verified-full.remote.json")
    assert receipt["rule_sha256"]==score.sha(FROZEN)
    assert receipt["source_manifest_sha256"]==score.sha(SRC/"scoring"/"manifest.json")
    return raw,filter_votes(raw,receipt["decisions"]),spend


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    plan=score.load(SRC/"plan.remote.json")
    assert plan["split"]==STAGE
    raw,prior,spend=readings()
    rng=random.Random(2026113021)
    targets,links,packets=[],{},{}
    for i,(row,refs) in enumerate(zip(plan["data"],live.references(plan),strict=True)):
        record=score.load(SRC/f"thread-{i:03d}.remote.json")
        assert record["plan_sha256"]==score.sha(SRC/"plan.remote.json")
        existing=prior[i]
        selected=[]
        missed=[]
        for k,g in sorted(existing["initial"].items()):
            gs=tuple(existing[a][k] for a in live.ARMS)
            original=tuple(raw[i][a][k] for a in live.ARMS)
            if g in {"F","U"}:
                continue
            if "U" not in gs and gs.count("F")==1:
                selected.append((k,live.ARMS[gs.index("F")]+"_exclusive"))
            elif "U" not in original and original.count("F")==1:
                selected.append((k,"raw_exclusive"))
            elif all(v in {"P","A"} for v in gs):
                missed.append((k,"neither_full"))
        selected.extend(rng.sample(missed,min(2,len(missed))))
        rng.shuffle(selected)
        for offset in range(0,len(selected),10):
            subset=selected[offset:offset+10]
            sides=[]
            for arm in live.ARMS:
                texts=[r["text"] for r in record["arms"][arm]["answers"] if r["text"]]
                rng.shuffle(texts)
                cases=[]
                for k,stratum in subset:
                    cid=score.digest(["paired-independent",i,arm,k])[:24]
                    links[cid]=[i,arm,k,stratum]
                    ref=refs[k]
                    cases.append({"id":cid,"reference":ref,"requirements":{"0":ref}})
                sides.append({"question":row["question"],"texts":texts or ["(No contribution.)"],
                  "nearby":{c["id"]:paired.neighbors(c["reference"],refs.values()) for c in cases},"cases":cases})
            rng.shuffle(sides)
            targets.append(sides)
    rng.shuffle(targets)
    for i,sides in enumerate(targets):
        p=f"{i:03d}"
        path=score.SCORE/"requests"/f"{p}.json"
        packet=paired.paired_packet([sides],rubric)
        packet["instructions"] += " The nearby positions are indexed by the case ID."
        score.save(path,packet)
        packets[p]={"sha256":score.sha(path),"cases":sum(len(group["cases"]) for group in sides)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"links_sha256":score.sha(LINKS),
         "code_sha256":score.sha(score.RUN/"score.py"),"packets":packets})
    print(json.dumps({"pairs":len(links)//2,"packets":len(packets),"threads":len(spend)}))


def aggregate():
    m=score.load(score.SCORE/"manifest.json")
    assert m["links_sha256"]==score.sha(LINKS)
    links=score.load(LINKS)
    reviews={}
    for p in m["packets"]:
        grades=score.load(score.SCORE/"responses"/f"{p}.validated.remote.json")["grades"]
        assert not (reviews.keys()&grades.keys())
        reviews.update(grades)
    assert reviews.keys()==links.keys()
    _,base,spend=readings()
    transitions=Counter()
    for cid,new in reviews.items():
        i,a,k,kind=links[cid]
        old=base[i][a][k]
        transitions[kind,a,old,new]+=1
        if old!=new:
            base[i][a][k]="U"
    print(json.dumps({**live.summary(base,spend,SRC/"plan.remote.json"),
          "audited_pairs":len(reviews)//2,
          "transitions":[[*k,v] for k,v in sorted(transitions.items())]}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()
