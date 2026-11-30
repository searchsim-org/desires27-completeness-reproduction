"""Independently check the new-position comparison and apparent misses."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys

import score

PRIMARY=score.RUN.with_name("gap-directed-20261129-v1")
sys.path.insert(0,str(PRIMARY))
import measure
META=score.SCORE/"audit.remote.json"


def prepare():
    arms,_=measure.data(PRIMARY/"scoring")
    plan=score.load(PRIMARY/"plan.remote.json")
    maps=score.load(score.MAPS)
    refs={r["id"]:r for r in score.load(score.FRAME)["references"]}
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    rng=random.Random(plan["seed"]+317)
    meta,packets,groups,strata={}, {}, [], []
    for cell in plan["cells"]:
        q,rep=cell["fold"],cell["rep"]
        raw=score.load(PRIMARY/f"pair-{q}-{rep}.remote.json")
        a=arms[q,rep]
        buckets={"directed_only":[],"fixed_only":[],"neither":[]}
        for r,g in sorted(a["start"].items()):
            if g in {"F","U"}:
                continue
            x,y=a["directed"][r],a["fixed"][r]
            if "U" in (x,y) or (x,y)==("F","F"):
                continue
            label="directed_only" if x=="F" else "fixed_only" if y=="F" else "neither"
            buckets[label].append(r)
        chosen=[]
        for label,items in buckets.items():
            n=min(len(items),2)
            strata.append({"fold":q,"rep":rep,"stratum":label,"available":len(items),"sampled":n})
            chosen.extend((r,label) for r in rng.sample(items,n))
        for arm in ("directed","fixed"):
            texts=[x["text"] for x in raw["arms"][arm]["outputs"]]
            rng.shuffle(texts)
            cases=[]
            for ref,label in chosen:
                cid=score.digest(["gap-audit",q,rep,arm,ref])[:24]
                parts=maps[ref]["map"]["required"]
                cases.append({"id":cid,"reference":refs[ref]["reference"],
                              "requirements":{str(i):x["t"] for i,x in enumerate(parts)}})
                meta[cid]={"key":[q,rep],"arm":arm,"ref":ref,"stratum":label,"first":a[arm][ref]}
            assert cases
            rng.shuffle(cases)
            groups.append({"question":cell["question"],"texts":texts,"cases":cases})
    rng.shuffle(groups)
    for i,row in enumerate(groups):
        label=f"{i:03d}"
        p=score.SCORE/"requests"/f"{label}.json"
        score.save(p,score.packet([row],rubric))
        packets[label]={"sha256":score.sha(p),"cases":len(row["cases"])}
    score.save(META,{"meta":meta,"sampling":strata})
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,
         "code_sha256":score.sha(Path(score.__file__)),"packets":packets,
         "meta_sha256":score.sha(META),"reserved_questions_opened":False})
    print(json.dumps({"paired_positions":len(meta)//2,"packets":len(packets)}))


def aggregate():
    a,_=measure.data(PRIMARY/"scoring")
    m=score.load(score.SCORE/"manifest.json")
    assert score.sha(META)==m["meta_sha256"]
    doc=score.load(META)
    responses={}
    for label,spec in m["packets"].items():
        grades=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")["grades"]
        assert len(grades)==spec["cases"] and not (responses.keys()&grades.keys())
        responses.update(grades)
    assert responses.keys()==doc["meta"].keys()
    transitions=Counter()
    for cid,r in doc["meta"].items():
        row=a[tuple(r["key"])][r["arm"]]
        before,after=r["first"],responses[cid]
        assert row[r["ref"]]==before
        transitions[r["stratum"],r["arm"],before,after]+=1
        if before!=after:
            row[r["ref"]]="U"
    print(json.dumps({"full":measure.compare(a,"directed","fixed",{"F"}),
        "full_or_partial":measure.compare(a,"directed","fixed",{"F","P"}),
        "paired_positions":len(responses)//2,"sampling":doc["sampling"],
        "transitions":[[*k,v] for k,v in sorted(transitions.items())],"reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","aggregate"))
    {"prepare":prepare,"aggregate":aggregate}[p.parse_args().operation]()
