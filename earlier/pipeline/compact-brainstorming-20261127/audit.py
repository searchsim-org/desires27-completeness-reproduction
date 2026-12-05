"""Freeze and reconcile the compact-brainstorming second-judge sample."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

SOURCE = score.RUN.parent/"compact-brainstorming-20261127-v1"
sys.path.insert(0,str(SOURCE))
import analysis

SEED=2026112723
QUOTAS={"independent_only":20,"solo_only":20,"partial":10,"absent":10}
SAMPLE=score.SCORE/"sample.remote.json"


def first(chunks,ref):
    grades={c[ref] for c in chunks}
    return next(v for v in ("F","U","P","A") if v in grades)


def select(pairs, rng):
    buckets=defaultdict(list)
    for (family,fold,rep),pair in sorted(pairs.items()):
        for ref in sorted(pair["cases"]):
            a,b=(first(c,ref) for c in pair["grades"])
            if "U" in (a,b) or (a,b)==("F","F"):
                continue
            stratum=("independent_only" if a=="F" else "solo_only" if b=="F"
                     else "partial" if "P" in (a,b) else "absent")
            buckets[family,fold,stratum].append((rep,ref))
    selected=defaultdict(list)
    counts=[]
    for family in ("qwen","mistral"):
        for stratum,quota in QUOTAS.items():
            sizes={q:min(quota//5,len(buckets[family,q,stratum])) for q in range(5)}
            while sum(sizes.values())<quota:
                available=[q for q in sizes if sizes[q]<len(buckets[family,q,stratum])]
                if not available:
                    break
                sizes[min(available,key=lambda q:(sizes[q],q))]+=1
            for fold,n in sizes.items():
                population=buckets[family,fold,stratum]
                counts.append({"family":family,"fold":fold,"stratum":stratum,
                               "available":len(population),"sampled":n})
                for rep,ref in rng.sample(population,n):
                    selected[family,fold,rep].append((stratum,ref))
    return selected,counts


def prepare():
    assert not SAMPLE.exists()
    pairs=analysis.data(SOURCE/"scoring")
    rng=random.Random(SEED)
    chosen,counts=select(pairs,rng)
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    groups,meta,packets=[],{},{}
    for key,targets in sorted(chosen.items()):
        pair=pairs[key]
        for arm,source in enumerate(pair["sources"]):
            cases=[]
            texts=[t for c in source for t in c["texts"]]
            rng.shuffle(texts)
            for stratum,ref in targets:
                cid=score.digest([SEED,key,arm,ref])[:24]
                cases.append({**pair["cases"][ref],"id":cid})
                meta[cid]={"key":key,"arm":arm,"ref":ref,"stratum":stratum,
                           "first":first(pair["grades"][arm],ref)}
            rng.shuffle(cases)
            groups.append({"texts":texts,"question":pair["question"],"cases":cases})
    rng.shuffle(groups)
    for i,g in enumerate(groups):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        packets[label]={"cases":len(g["cases"]),"sha256":score.sha(path)}
    score.save(SAMPLE,{"meta":meta,"sampling":counts,"seed":SEED})
    score.save(score.SCORE/"manifest.json",{"packets":packets,"model":score.MODEL,
               "code_sha256":score.sha(Path(score.__file__)),"sample_sha256":score.sha(SAMPLE),
               "reserved_questions_opened":False})
    print(json.dumps({"pairs":len(meta)//2,"packets":len(packets)}))


def summarize():
    manifest=score.load(score.SCORE/"manifest.json")
    assert score.sha(SAMPLE)==manifest["sample_sha256"]
    sample=score.load(SAMPLE)
    judged={}
    for label,spec in manifest["packets"].items():
        grades=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")["grades"]
        assert len(grades)==spec["cases"] and not grades.keys() & judged.keys()
        judged.update(grades)
    assert judged.keys()==sample["meta"].keys()
    counts=defaultdict(Counter)
    overrides=set()
    for cid,row in sample["meta"].items():
        key=tuple(row["key"])
        a,b=row["first"],judged[cid]
        counts[key[0],row["stratum"],analysis.ARMS[row["arm"]]][f"{a}->{b}"]+=1
        if (a=="F")!=(b=="F") or b=="U":
            overrides.add((key,row["arm"],row["ref"]))
    pairs=analysis.data(SOURCE/"scoring")
    print(json.dumps({"pairs":len(judged)//2,"arm_decisions":len(judged),
        "strict_disagreements":len(overrides),
        "full":analysis.estimate(pairs,{"F"},overrides),
        "sampling":sample["sampling"],"model":score.MODEL,
        "transitions":[{"family":f,"stratum":s,"arm":a,"counts":v}
                       for (f,s,a),v in sorted(counts.items())],
        "reserved_questions_opened":False}))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[parser.parse_args().operation]()
