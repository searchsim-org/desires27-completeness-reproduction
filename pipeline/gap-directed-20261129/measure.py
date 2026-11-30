"""Score blind continuation records and aggregate paired discovery."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

import run
import score

LINKS=score.SCORE/"links.remote.json"
ARMS=("directed","fixed","independent")


def prepare():
    plan=run.load(run.ROOT/"plan.remote.json")
    assert plan["scorer"]==score.sha(Path(score.__file__)) and plan["analysis"]==score.sha(Path(__file__))
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest()==score.CRITERION_SHA
    frame=score.load(score.FRAME)["references"]
    maps=score.load(score.MAPS)
    refs=defaultdict(list)
    for r in frame:
        refs[r["fold"]].append(r)
    rng=random.Random(run.SEED)
    pending,links=[],[]
    for cell in plan["cells"]:
        q,rep=cell["fold"],cell["rep"]
        src=run.load(run.ROOT/f"pair-{q}-{rep}.remote.json")
        assert src["plan"]==score.sha(run.ROOT/"plan.remote.json")
        for arm,record in src["arms"].items():
            cases,ids=[],{}
            for r in refs[q]:
                assert r["issue"]==cell["issue"]
                req=maps[r["id"]]
                assert req["valid"] and not req["unresolved"]
                cid=score.digest([q,rep,arm,r["id"]])[:24]
                ids[cid]=r["id"]
                cases.append({"id":cid,"reference":r["reference"],"requirements":{
                      str(i):w["t"] for i,w in enumerate(req["map"]["required"])}})
            texts=[x["text"] for x in record["outputs"]]
            rng.shuffle(texts)
            pending.append((q,rep,arm,ids,{"question":cell["question"],"texts":texts,"cases":cases}))
        links.append({"fold":q,"rep":rep,"fallback":src["fallback"],"router_tokens":run.total([src["router"]]),
              "directed":src["arms"]["directed"]["spent"],"fixed":src["arms"]["fixed"]["spent"],
              "independent":run.total(cell["baseline"]),"directed_reply_cap":src["common_output_cap"],
              "fixed_reply_cap":src["fixed_output_cap"]})
    rng.shuffle(pending)
    packets={}
    for i,(q,rep,arm,ids,g) in enumerate(pending):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        packets[label]={"sha256":score.sha(path),"cases":len(ids),"ids":ids,"key":[q,rep,arm]}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"packets":packets,
        "code_sha256":score.sha(Path(score.__file__)),"links_sha256":score.sha(LINKS),
        "reserved_questions_opened":False})
    print(json.dumps({"packets":len(packets),"pairs":len(links)}))


def data(root=None):
    root=score.SCORE if root is None else root
    manifest=score.load(root/"manifest.json")
    path=root/"links.remote.json"
    assert manifest["links_sha256"]==score.sha(path)
    arms=defaultdict(dict)
    for label,d in manifest["packets"].items():
        g=score.load(root/"responses"/f"{label}.validated.remote.json")["grades"]
        assert g.keys()==d["ids"].keys()
        q,rep,arm=d["key"]
        arms[q,rep][arm]={d["ids"][k]:val for k,val in g.items()}
    old=run.SOURCE/"scoring"
    mods=score.load(old/"manifest.json")
    assert score.sha(old/"links.remote.json")==mods["links_sha256"]
    keys={m["chunk_key"]:(l,m) for l,m in mods["packets"].items() if l!="check"}
    aliases=defaultdict(dict)
    for r in score.load(score.FRAME)["references"]:
        aliases[r["fold"]][r["reference_id"]]=r["id"]
    for t in score.load(old/"links.remote.json"):
        if (t["family"],t["policy"],t["checkpoint"])!=("qwen","standpoint",10):
            continue
        q,rep=t["fold"],t["repetition"]
        start,end=t["chunk_keys"]
        for tag,k in (("start",start),("independent",end)):
            label,d=keys[k]
            g=score.load(old/"responses"/f"{label}.validated.remote.json")["grades"]
            assert g.keys()==set(d["case_ids"])
            arms[q,rep][tag]={aliases[q][r]:g[c] for r,c in zip(d["reference_ids"],d["case_ids"],strict=True)}
        assert all(g.keys()==arms[q,rep]["start"].keys() for g in arms[q,rep].values())
    assert len(arms)==10 and all(set(x)==set(ARMS)|{"start"} for x in arms.values())
    return arms,score.load(path)


def v(g,accepted):
    return [1] if g in accepted else [0,1] if g=="U" else [0]


def compare(arms,left,right,accepted):
    by_question=[]
    for q in range(5):
        values=[]
        for rep in (1,2):
            d=arms[q,rep]
            z=[[(a-b)*(1-s) for a in v(d[left][ref],accepted) for b in v(d[right][ref],accepted)
                for s in v(start,accepted)] for ref,start in d["start"].items()]
            values.append([100*sum(f(x) for x in z)/len(z) for f in (min,max)])
        by_question.append([mean(x[i] for x in values) for i in (0,1)])
    return {"question_pp":by_question,"mean_pp":[mean(x[i] for x in by_question) for i in (0,1)]}


def aggregate():
    arms,spend=data()
    out={f"{l}_minus_{r}":{m:compare(arms,l,r,t) for m,t in
                         (("full",{"F"}),("full_or_partial",{"F","P"}))}
          for l,r in (("directed","fixed"),("directed","independent"),("fixed","independent"))}
    print(json.dumps({"comparisons":out,"spend":spend,"reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","aggregate"))
    {"prepare":prepare,"aggregate":aggregate}[p.parse_args().operation]()
