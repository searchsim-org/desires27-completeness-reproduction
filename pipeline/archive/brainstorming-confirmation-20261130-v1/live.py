"""Append immutable blinded packets as matched generation traces become available."""
from collections import defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

import paired
import score

GEN = score.RUN
PLAN = GEN/"plan.remote.json"
LINKS = score.SCORE/"links.remote.json"
METRICS={"full":{"F"},"full_or_partial":{"F","P"}}
FAMILIES=("qwen","mistral")
CONTROLS=("sequential","single")
CHUNK=16


def publish(path,value):
    tmp=path.with_suffix(".pending")
    with tmp.open("w") as f:
        json.dump(value,f,indent=2)
    tmp.replace(path)


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    plan=score.load(PLAN)
    manifest_path=score.SCORE/"manifest.json"
    if manifest_path.exists():
        manifest=score.load(manifest_path)
        assert manifest["plan_sha256"]==score.sha(PLAN)
        packets=manifest["packets"]
        spend=manifest["spend"]
    else:
        packets={}
        spend=[]
    received={(row["family"],row["index"]) for row in spend}
    widths=[(r["reference_count"]+CHUNK-1)//CHUNK for r in plan["data"]]
    offsets=[sum(widths[:i])*len(CONTROLS) for i in range(len(widths))]
    per_family=sum(widths)*len(CONTROLS)
    expected_packets=per_family*len(FAMILIES)
    assert expected_packets<1000
    jobs=[]
    for family_num,family in enumerate(FAMILIES):
        for i,row in enumerate(plan["data"]):
            target=GEN/f"{family}-thread-{i:03d}.remote.json"
            if (family,i) not in received and target.is_file():
                jobs.append((family_num,family,i,row,target))
    for family_num,family,i,row,target in jobs:
        rng=random.Random(plan["seed"]+family_num*1000+i)
        trace=score.load(target)
        assert trace["plan_sha256"]==score.sha(PLAN)
        reference_file=Path(row["reference_file"])
        assert score.sha(reference_file)==row["reference_sha256"]
        refs={str(r["id"]):r["summary"] for r in score.load(reference_file)}
        assert len(refs)==row["reference_count"]
        for j,other in enumerate(CONTROLS):
            arms=("independent",other)
            cell=f"{family}-{i:03d}-{other}"
            checkpoint=trace["contrasts"][other]
            n=checkpoint["matched_visible_tokens"]
            texts={}
            cost={}
            for arm in arms:
                sources=checkpoint["inputs"][arm]
                assert sum(s["visible_tokens"] for s in sources)==n
                texts[arm]=[s["text"] for s in sources]
                rng.shuffle(texts[arm])
                cost[arm]=sum(s["input_tokens"]+s["charged_output_tokens"] for s in sources)
            full_cost={arm:trace["full_costs"][arm] for arm in arms}
            spend.append({"cell":cell,"family":family,"index":i,"domain":row["domain"],
                          "comparator":other,"n_refs":len(refs),"matched_visible_tokens":n,
                          "cost":cost,"candidate_counts":{a:len(texts[a]) for a in arms},
                          "full_cost":full_cost})
            targets=list(refs.items())
            rng.shuffle(targets)
            for step in range(0,len(targets),CHUNK):
                block=targets[step:step+CHUNK]
                sides=[]
                ids={}
                for arm in arms:
                    cases=[]
                    for ref,text in block:
                        cid=score.digest(["brainstorm-confirm",cell,arm,ref])[:24]
                        ids[cid]=[cell,arm,ref]
                        cases.append({"id":cid,"reference":text,"requirements":{"0":text}})
                    sides.append({"question":row["question"],"texts":texts[arm],
                       "nearby":{c["id"]:paired.neighbors(c["reference"],refs.values()) for c in cases},
                       "cases":cases})
                rng.shuffle(sides)
                label=f"{family_num*per_family+offsets[i]+j*widths[i]+step//CHUNK:03d}"
                path=score.SCORE/"requests"/f"{label}.json"
                pkt=paired.paired_packet([sides],rubric)
                pkt["instructions"] += " Nearby positions are indexed by case ID."
                if path.exists():
                    assert score.load(path)==pkt
                else:
                    score.save(path,pkt)
                packets[label]={"sha256":score.sha(path),"cases":len(ids),"ids":ids}
    if jobs:
        publish(manifest_path,{"model":score.MODEL,"spend":spend,
               "plan_sha256":score.sha(PLAN),"code_sha256":score.sha(score.RUN/"score.py"),"packets":packets})
    complete=len(spend)//2
    print(json.dumps({"new_cells":len(jobs),"ready_cells":complete,"expected_cells":2*len(plan["data"]),
                      "total_packets":len(packets),"complete":complete==2*len(plan["data"])}))


def read(root=GEN):
    paths=root/"scoring"
    manifest=score.load(paths/"manifest.json")
    assert manifest["plan_sha256"]==score.sha(root/"plan.remote.json")
    by=defaultdict(lambda:defaultdict(dict))
    for label,entry in manifest["packets"].items():
        grades=score.load(paths/"responses"/f"{label}.validated.remote.json")["grades"]
        assert grades.keys()==entry["ids"].keys()
        for cid,(cell,arm,ref) in entry["ids"].items():
            assert ref not in by[cell][arm]
            by[cell][arm][ref]=grades[cid]
    return by,manifest["spend"]


def possible(grade,want):
    if isinstance(grade,(list,tuple)):
        return tuple(sorted({v for label in grade for v in possible(label,want)}))
    return (0,1) if grade=="U" else (int(grade in want),)


def recall(grades,accepted):
    values=[possible(g,accepted) for g in grades.values()]
    return [100*mean(f(x) for x in values) for f in (min,max)]


def contrast(arms,other,labels):
    values=[]
    assert set(arms["independent"])==set(arms[other])
    for k,g in arms["independent"].items():
        d=[a-b for a in possible(g,labels) for b in possible(arms[other][k],labels)]
        values.append((min(d),max(d)))
    return [100*mean(v[j] for v in values) for j in (0,1)]


def stats(rows,outcomes):
    by=defaultdict(lambda:defaultdict(list))
    for row in rows:
        by[row["domain"]][row["index"]].append(outcomes[row["cell"]])
    domain_means=[]
    for _,group in sorted(by.items()):
        domain_means.append([[mean(estimate[j] for estimate in v) for j in (0,1)]
                             for _,v in sorted(group.items())])
    data=[x for group in domain_means for x in group]
    rng=random.Random(2026113033)
    boot=[]
    for _ in range(3000):
        draws=sum((rng.choices(s,k=len(s)) for s in domain_means),[])
        boot.append([mean(x[j] for x in draws) for j in (0,1)])
    return {"judgment_bounds_pp":[mean(x[j] for x in data) for j in (0,1)],
            "thread_bootstrap_envelope_pp":[sorted(x[0] for x in boot)[75],sorted(x[1] for x in boot)[2924]]}


def summary(votes,spend,plan_path=PLAN):
    n=len(score.load(plan_path)["data"])
    assert len(spend)==2*len(FAMILIES)*n
    rows=[]
    for row in spend:
        cell,other=row["cell"],row["comparator"]
        assert len(votes[cell]["independent"])==row["n_refs"]
        rows.append({**row,
            "effects":{m:contrast(votes[cell],other,t) for m,t in METRICS.items()},
            "recall":{arm:{m:recall(grades,t) for m,t in METRICS.items()}
                      for arm,grades in votes[cell].items()}})
    effects={}
    for other in CONTROLS:
        effects[other]={}
        for family in (*FAMILIES,"pooled"):
            group=[r for r in rows if r["comparator"]==other and (family=="pooled" or r["family"]==family)]
            effects[other][family]={m:stats(group,{r["cell"]:r["effects"][m] for r in group}) for m in METRICS}
            effects[other][family]["mean_recall_pct"]={
                arm:{m:[mean(r["recall"][arm][m][j] for r in group) for j in (0,1)] for m in METRICS}
                for arm in ("independent",other)}
            signs=defaultdict(list)
            for r in group:
                signs[r["index"]].append(r["effects"]["full"])
            bounds=[[mean(x[j] for x in data) for j in (0,1)] for data in signs.values()]
            effects[other][family]["direction_by_thread"]={
                "independent":sum(v[0]>0 for v in bounds),
                "solo":sum(v[1]<0 for v in bounds),
                "tie":sum(v==[0,0] for v in bounds),
                "unresolved":sum(v[0]<=0<=v[1] and v!=[0,0] for v in bounds)}
            effects[other][family]["mean_matching_visible_tokens"]=mean(r["matched_visible_tokens"] for r in group)
            effects[other][family]["independent_no_costlier"] = sum(
                r["cost"]["independent"]<=r["cost"][other] for r in group)
            effects[other][family]["mean_scored_tokens"]={a:mean(r["cost"][a] for r in group)
                                                         for a in ("independent",other)}
    return {"threads":n,"families":FAMILIES,"effects":effects,"by_cell":rows,"overton_reserve_opened":False}


if __name__=="__main__":
    {"prepare":prepare,"aggregate":lambda:print(json.dumps(summary(*read())))}[sys.argv[1]]()
