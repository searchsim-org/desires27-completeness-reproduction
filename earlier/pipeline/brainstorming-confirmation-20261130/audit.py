"""Blinded review of the matched independent-versus-brainstorming differences."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

import live
import paired
import score
from verify_live import filter_votes, FROZEN

SRC=score.RUN.with_name("brainstorming-confirmation-20261130-v1")
LINKS=score.SCORE/"audit.remote.json"


def readings():
    raw,spend=live.read(SRC)
    rec=score.load(SRC/"scoring"/"verified-full.remote.json")
    assert rec["rule_sha256"]==score.sha(FROZEN)
    assert rec["source_manifest_sha256"]==score.sha(SRC/"scoring"/"manifest.json")
    return raw,filter_votes(raw,rec["decisions"]),spend


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    plan=score.load(SRC/"plan.remote.json")
    raw,strict,spend=readings()
    rng=random.Random(2026113037)
    pending,manifest,links=[],{},{}
    for row in spend:
        i,cell,other,family=row["index"],row["cell"],row["comparator"],row["family"]
        spec=plan["data"][i]
        ref_path=Path(spec["reference_file"])
        assert score.sha(ref_path)==spec["reference_sha256"]
        targets={str(c["id"]):c["summary"] for c in score.load(ref_path)}
        trace=score.load(SRC/f"{family}-thread-{i:03d}.remote.json")
        assert trace["plan_sha256"]==score.sha(SRC/"plan.remote.json")
        arms=("independent",other)
        first=strict[cell]
        selected,misses=[],[]
        for ref in sorted(targets):
            a=tuple(first[arm][ref] for arm in arms)
            b=tuple(raw[cell][arm][ref] for arm in arms)
            if "U" not in a and a.count("F")==1:
                selected.append((ref,"independent_only" if a[0]=="F" else "solo_only"))
            elif "U" not in b and b.count("F")==1:
                selected.append((ref,"raw_exclusive"))
            elif all(x in {"A","P"} for x in a):
                misses.append((ref,"neither"))
        selected.extend(rng.sample(misses,min(2,len(misses))))
        rng.shuffle(selected)
        for offset in range(0,len(selected),10):
            chunk=selected[offset:offset+10]
            sides=[]
            for arm in arms:
                texts=[s["text"] for s in trace["contrasts"][other]["inputs"][arm]]
                rng.shuffle(texts)
                cases=[]
                for ref,tag in chunk:
                    cid=score.digest(["brainstorm-audit",cell,arm,ref])[:24]
                    links[cid]=[cell,arm,ref,tag]
                    text=targets[ref]
                    cases.append({"id":cid,"reference":text,"requirements":{"0":text}})
                sides.append({"question":spec["question"],"texts":texts,"cases":cases,
                    "nearby":{c["id"]:paired.neighbors(c["reference"],targets.values()) for c in cases}})
            rng.shuffle(sides)
            pending.append(sides)
    rng.shuffle(pending)
    assert len(pending)<1000
    for i,sides in enumerate(pending):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        pkt=paired.paired_packet([sides],rubric)
        pkt["instructions"] += " Nearby positions are indexed by case ID."
        score.save(path,pkt)
        manifest[label]={"sha256":score.sha(path),"cases":sum(len(x["cases"]) for x in sides)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"code_sha256":score.sha(score.RUN/"score.py"),
                  "links_sha256":score.sha(LINKS),"packets":manifest})
    print(json.dumps({"positions":len(links)//2,"packets":len(manifest)}))


def aggregate():
    m=score.load(score.SCORE/"manifest.json")
    assert m["links_sha256"]==score.sha(LINKS)
    links=score.load(LINKS)
    grades={}
    for p in m["packets"]:
        results=score.load(score.SCORE/"responses"/f"{p}.validated.remote.json")["grades"]
        assert not (results.keys()&grades.keys())
        grades.update(results)
    assert grades.keys()==links.keys()
    _,v,spend=readings()
    checks=Counter()
    for cid,x in grades.items():
        cell,arm,ref,stratum=links[cid]
        before=v[cell][arm][ref]
        checks[cell.rsplit("-",1)[-1],stratum,arm,before,x]+=1
        if before!=x:
            v[cell][arm][ref]=[before,x]
    report=live.summary(v,spend,SRC/"plan.remote.json")
    print(json.dumps({**report,"audited_positions":len(grades)//2,
                     "transitions":[[*k,n] for k,n in sorted(checks.items())]}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()
