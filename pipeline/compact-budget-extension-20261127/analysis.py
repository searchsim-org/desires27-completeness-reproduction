"""Score new solo continuations and retain the frozen earlier scores."""
import argparse
import importlib.util
import json
from pathlib import Path
import random
import sys

import run
import score

LINKS=score.SCORE/"links.remote.json"


def comparator():
    spec=importlib.util.spec_from_file_location("compact_analysis",run.SOURCE/"analysis.py")
    prior=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    prior.OLD=run.RUN.parent/"topic-coverage-20261123-v1"/"scoring"
    return prior


def prepare():
    lock=run.load(run.RUN/"plan.remote.json")
    assert lock["analysis"]==score.sha(Path(__file__)) and lock["score"]==score.sha(Path(score.__file__))
    assert not lock["reserved_questions_opened"]
    src=run.load(run.SOURCE/"plan.remote.json")
    frame=comparator().frame()
    maps=score.load(score.MAPS)
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest()==score.CRITERION_SHA
    links,pending=[],[]
    for c in src["cells"]:
        family,fold,rep=(c[k] for k in ("family","fold","rep"))
        d=run.load(run.RUN/f"pair-{family}-{fold}-{rep}.remote.json")
        assert d["plan"]==score.sha(run.RUN/"plan.remote.json")
        assert all(r["issue"]==c["issue"] for r in frame[fold].values())
        keys=[]
        for idx,event in enumerate(d["extra"]):
            key=score.digest([family,fold,rep,idx,event["text"]])
            keys.append(key)
            cases,aliases=[],{}
            for ref,r in frame[fold].items():
                req=maps[ref]
                assert req["valid"] and not req["unresolved"]
                cid=score.digest([key,ref])[:24]
                cases.append({"id":cid,"reference":r["reference"],
                      "requirements":{str(i):t["t"] for i,t in enumerate(req["map"]["required"])}})
                aliases[cid]=ref
            pending.append((key,aliases,{"texts":[event["text"]],"question":c["question"],"cases":cases}))
        links.append({"key":[family,fold,rep],"keys":keys,"comparable":d["comparable"],
                      "independent_budget":d["budget"],"solo_used":d["used"]})
    random.Random(run.SEED).shuffle(pending)
    packets={}
    for i,(key,aliases,g) in enumerate(pending):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        packets[label]={"key":key,"refs":aliases,"cases":len(aliases),"sha256":score.sha(path)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"packets":packets,
        "code_sha256":score.sha(Path(score.__file__)),"links_sha256":score.sha(LINKS),
        "reserved_questions_opened":False})
    print(json.dumps({"pairs":len(links),"packets":len(packets)}))


def summarize():
    prior=comparator()
    pairs=prior.data(run.SOURCE/"scoring")
    m=score.load(score.SCORE/"manifest.json")
    assert score.sha(LINKS)==m["links_sha256"]
    new={}
    for label,d in m["packets"].items():
        grades=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")["grades"]
        assert grades.keys()==d["refs"].keys()
        new[d["key"]]={d["refs"][cid]:v for cid,v in grades.items()}
    rows=score.load(LINKS)
    for d in rows:
        key=tuple(d["key"])
        for k in d["keys"]:
            assert new[k].keys()==pairs[key]["grades"][1][0].keys()
            pairs[key]["grades"][1].append(new[k])
    print(json.dumps({"full":prior.estimate(pairs,{"F"}),"full_or_partial":prior.estimate(pairs,{"F","P"}),
          "spend":[{k:v for k,v in d.items() if k!="keys"}|{"extra_calls":len(d["keys"])} for d in rows],
          "reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[p.parse_args().operation]()
