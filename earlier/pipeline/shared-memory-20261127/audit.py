"""Audit decisions that distinguish the shared and private continuations."""
import argparse
from collections import Counter,defaultdict
import importlib.util
import json
from pathlib import Path
import random
import sys

import score

SOURCE=score.RUN.parent/"shared-memory-20261127-v1"
sys.path.insert(0,str(SOURCE))
import reconcile_archive
import analysis
import run

PATH=score.SCORE/"sample.remote.json"
SEED=2026112747
QUOTAS={"shared_only":20,"private_only":20,"partial":10,"absent":10}
ARMS=("shared","private")


def verdict(chunks,ref):
    grades={g[ref] for g in chunks}
    return next(v for v in ("F","U","P","A") if v in grades)


def group_sample(rows,rng):
    counts=[]
    selected=defaultdict(list)
    buckets=defaultdict(list)
    for key,row in sorted(rows.items()):
        f,q,rep=key
        for ref in sorted(row["start"][0]):
            if verdict(row["start"]+row["joint"],ref) in ("F","U"):
                continue
            a,b=(verdict(row["by_cap"]["budget"][arm],ref) for arm in ARMS)
            if "U" in (a,b) or (a,b)==("F","F"):
                continue
            rank=("shared_only" if a=="F" else "private_only" if b=="F"
                  else "partial" if "P" in (a,b) else "absent")
            buckets[f,q,rank].append((rep,ref))
    for f in run.FAMILIES:
        for rank,quota in QUOTAS.items():
            sizes={q:min(quota//5,len(buckets[f,q,rank])) for q in range(5)}
            while sum(sizes.values())<quota:
                available=[q for q in sizes if sizes[q]<len(buckets[f,q,rank])]
                if not available:
                    break
                sizes[min(available,key=lambda q:(sizes[q],q))]+=1
            for q,n in sizes.items():
                bucket=buckets[f,q,rank]
                counts.append({"family":f,"fold":q,"stratum":rank,"available":len(bucket),"sampled":n})
                for rep,ref in rng.sample(bucket,n):
                    selected[f,q,rep].append((rank,ref))
    return selected,counts


def prepare():
    rows=analysis.data(SOURCE/"scoring")
    rng=random.Random(SEED)
    chosen,counts=group_sample(rows,rng)
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest()==score.CRITERION_SHA
    maps=score.load(score.MAPS)
    refs={r["id"]:r for r in score.load(score.FRAME)["references"]}
    groups,meta=[],{}
    for key,items in sorted(chosen.items()):
        f,q,rep=key
        folder=run.ROOT/run.FAMILIES[f][0]
        plan=run.load(folder/"plan.remote.json")
        idx,= [i for i,c in enumerate(plan["cells"]) if (q,rep)==(c["fold"],c["rep"])]
        archived=run.load(folder/f"pair-{idx:02d}.remote.json")
        private=run.load(SOURCE/f"pair-{f}-{idx:02d}.remote.json")
        for arm,sources in (("shared",archived["arms"]["society"]["turns"]),("private",private["turns"])):
            texts=[r["text"] for r in sources[1:]]
            rng.shuffle(texts)
            cases=[]
            for rank,ref in items:
                cid=score.digest([SEED,key,arm,ref])[:24]
                req=maps[ref]
                assert req["valid"] and not req["unresolved"]
                cases.append({"id":cid,"reference":refs[ref]["reference"],
                     "requirements":{str(i):v["t"] for i,v in enumerate(req["map"]["required"])}})
                original=verdict(rows[key]["by_cap"]["budget"][arm],ref)
                meta[cid]={"key":key,"arm":arm,"ref":ref,"stratum":rank,"first":original}
            rng.shuffle(cases)
            groups.append({"question":plan["cells"][idx]["question"],"texts":texts,"cases":cases})
    rng.shuffle(groups)
    packets={}
    for i,g in enumerate(groups):
        label=f"{i:03d}"
        p=score.SCORE/"requests"/f"{label}.json"
        score.save(p,score.packet([g],rubric))
        packets[label]={"sha256":score.sha(p),"cases":len(g["cases"])}
    score.save(PATH,{"meta":meta,"sampling":counts,"seed":SEED})
    score.save(score.SCORE/"manifest.json",{"packets":packets,"model":score.MODEL,
        "sample_sha256":score.sha(PATH),"code_sha256":score.sha(Path(score.__file__)),
        "reserved_questions_opened":False})
    print(json.dumps({"pairs":len(meta)//2,"packets":len(packets)}))


def summarize():
    manifest=score.load(score.SCORE/"manifest.json")
    assert manifest["sample_sha256"]==score.sha(PATH)
    doc=score.load(PATH)
    confirmed={}
    for label,p in manifest["packets"].items():
        d=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")["grades"]
        assert len(d)==p["cases"] and not confirmed.keys()&d.keys()
        confirmed.update(d)
    assert confirmed.keys()==doc["meta"].keys()
    override=set()
    counts=defaultdict(Counter)
    for cid,r in doc["meta"].items():
        second=confirmed[cid]
        counts[r["key"][0],r["stratum"],r["arm"]][f"{r['first']}->{second}"]+=1
        if (r["first"]=="F")!=(second=="F") or second=="U":
            override.add((tuple(r["key"]),r["arm"],r["ref"]))
    rows=analysis.data(SOURCE/"scoring")
    print(json.dumps({"pairs":len(confirmed)//2,"decisions":len(confirmed),
        "observed_disagreements":len(override),
        "audited":analysis.estimate(rows,cuts=("budget",),arms=("private",),metrics=("full",),overrides=override),
        "sampling":doc["sampling"],"transitions":[{"family":f,"stratum":s,"arm":a,"counts":v}
                       for (f,s,a),v in sorted(counts.items())],"reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[p.parse_args().operation]()
