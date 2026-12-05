"""Measure paired discovery at the WildSCOPE development and confirmation stages."""
from collections import defaultdict, Counter
from hashlib import sha256
import json
from pathlib import Path
import random
from statistics import mean
import sys

import paired
import score

GEN = score.RUN
PLAN = GEN/"plan.remote.json"
WILD = GEN.parent/"gap-directed-wildscope-20261129-v1"
LINKS = score.SCORE/"links.remote.json"
ARMS = ("society","solo")
METRICS = {"full":{"F"}, "full_or_partial":{"F","P"}}


def references(plan):
    stamp = WILD/"sample.remote.json"
    assert score.sha(stamp)==plan["sample_sha256"]
    sample=score.load(stamp)
    root=Path(sample["source"])
    index={(d,r["id"]):r for d,splits in sample["split"].items() for r in splits[plan["split"]]}
    for row in plan["data"]:
        meta=index[row["domain"],row["key"]]
        clusters=score.load(root/meta["clusters_file"])
        assert len(clusters)==row["cluster_count"]
        yield {str(c["id"]): c["summary"] for c in clusters}


def support():
    audit=WILD/"reference-audit"/"scoring"
    manifest=score.load(audit/"manifest.json")
    judgement={}
    for tag in manifest["packets"]:
        judgement.update(score.load(audit/"responses"/f"{tag}.validated.remote.json")["grades"])
    subset=defaultdict(set)
    for row in score.load(WILD/"development-reference-provenance.remote.json")["references"]:
        d,k,c=row["key"]
        cid=score.digest([2026112917,d,k,c])[:24]
        if judgement[cid]=="F":
            subset[d,k].add(str(c))
    return subset


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    plan=score.load(PLAN)
    rng=random.Random(plan["seed"]+13)
    targets,packets,spend=[],{},[]
    supported=support() if plan["split"]=="development" else {}
    for i,(row,refs) in enumerate(zip(plan["data"],references(plan),strict=True)):
        t=score.load(GEN/f"thread-{i:03d}.remote.json")
        assert t["plan_sha256"]==score.sha(PLAN)
        assert len(t["arms"]["society"]["answers"])==len(t["arms"]["solo"]["answers"])
        arms={a:[x["text"] for x in t["arms"][a]["answers"] if x["text"]] for a in ARMS}
        arms["initial"]=[x["text"] for x in t["initials"] if x["text"]]
        for sources in arms.values():
            rng.shuffle(sources)
        matched=sorted(supported.get((row["domain"],row["key"]),set()))
        spend.append({"index":i,"domain":row["domain"],"budget":t["budget"],"reference_count":len(refs),
                      "supported_refs":matched,"turns":len(t["arms"]["solo"]["answers"]),
                      "spend":{a:t["arms"][a]["tokens"] for a in ARMS}})
        items=list(refs.items())
        rng.shuffle(items)
        # Keep both procedures and the shared start together in each packet.
        for offset in range(0,len(items),12):
            chunk=items[offset:offset+12]
            groups=[]
            for arm in ("initial",*ARMS):
                cases=[]
                for key,text in chunk:
                    cid=score.digest(["paired-live",plan["seed"],i,arm,key])[:24]
                    cases.append({"id":cid,"reference":text,"requirements":{"0":text}})
                groups.append({"question":row["question"],"texts":arms[arm] or ["(No contribution.)"],
                    "nearby":{c["id"]:paired.neighbors(text,refs.values())
                              for c,(_,text) in zip(cases,chunk,strict=True)},
                    "cases":cases,"mapping":{c["id"]:[i,arm,k]
                              for c,(k,_) in zip(cases,chunk,strict=True)}})
            rng.shuffle(groups)
            targets.append(groups)
    rng.shuffle(targets)
    for i,g in enumerate(targets):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        ids={cid:line for group in g for cid,line in group["mapping"].items()}
        packet=paired.paired_packet([g],rubric)
        packet["instructions"]=packet["instructions"].replace("the two groups", "the three groups")
        packet["instructions"] += " The nearby positions are indexed by the case ID."
        score.save(path,packet)
        packets[label]={"sha256":score.sha(path),"cases":len(ids),"ids":ids}
    score.save(LINKS,spend)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"links_sha256":score.sha(LINKS),
            "plan_sha256":score.sha(PLAN),"code_sha256":score.sha(score.RUN/"score.py"),"packets":packets})
    print(json.dumps({"packets":len(packets),"threads":len(spend),"references":sum(x["reference_count"] for x in spend)}))


def read(root=GEN):
    location=root/"scoring"
    links=location/"links.remote.json"
    plan=root/"plan.remote.json"
    m=score.load(location/"manifest.json")
    assert m["links_sha256"]==score.sha(links) and m["plan_sha256"]==score.sha(plan)
    by=defaultdict(lambda:defaultdict(dict))
    for label,row in m["packets"].items():
        g=score.load(location/"responses"/f"{label}.validated.remote.json")["grades"]
        assert g.keys()==row["ids"].keys()
        for cid,(i,arm,ref) in row["ids"].items():
            assert ref not in by[i][arm]
            by[i][arm][ref]=g[cid]
    return by,score.load(links)


def possible(g,accepted):
    return (0,1) if g=="U" else (int(g in accepted),)


def compare(data,refs,accepted):
    bounds=[]
    for key in refs:
        z=[(s-b)*(1-a) for a in possible(data["initial"][key],accepted)
                         for s in possible(data["society"][key],accepted)
                         for b in possible(data["solo"][key],accepted)]
        bounds.append((min(z),max(z)))
    return [100*mean(b[i] for b in bounds) for i in (0,1)]


def summary(votes,spend,plan_path=PLAN):
    rows=[]
    for entry in spend:
        i=entry["index"]
        arms=votes[i]
        refs=arms["initial"].keys()
        assert len(refs)==entry["reference_count"] and all(refs==arms[a].keys() for a in ARMS)
        case={**entry}
        case.pop("supported_refs")
        case["coverage"]={k:compare(arms,refs,labels) for k,labels in METRICS.items()}
        if entry["supported_refs"]:
            case["supported"]={k:compare(arms,entry["supported_refs"],labels) for k,labels in METRICS.items()}
        rows.append(case)
    pools=defaultdict(list)
    for row in rows:
        pools[row["domain"]].append(row)
    rng=random.Random(2026113019)
    boot=[sum((rng.choices(by,k=len(by)) for _,by in sorted(pools.items())),[]) for _ in range(3000)]
    metrics={}
    subsets=("coverage","supported") if all("supported" in r for r in rows) else ("coverage",)
    for key in subsets:
        metrics[key]={}
        for m in METRICS:
            bounds=[mean(r[key][m][i] for r in rows) for i in (0,1)]
            lo=sorted(mean(r[key][m][0] for r in sample) for sample in boot)[75]
            hi=sorted(mean(r[key][m][1] for r in sample) for sample in boot)[2924]
            metrics[key][m]={"judgment_bounds_pp":bounds,"thread_bootstrap_envelope_pp":[lo,hi]}
    return {"threads":len(rows),"split":score.load(plan_path)["split"],"effects":metrics,"by_thread":rows,
            "mean_tokens":{a:mean(r["spend"][a] for r in rows) for a in ARMS},
            "full_turns":sum(r["turns"]==5 for r in rows)}


if __name__=="__main__":
    {"prepare":prepare,"aggregate":lambda:print(json.dumps(summary(*read())))}[sys.argv[1]]()
