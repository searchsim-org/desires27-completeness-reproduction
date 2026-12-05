"""Compare the original pooled judge on the same held-out human-labeled sets."""
from collections import defaultdict
import json
from pathlib import Path
import random
import sys

import score

SOURCE = score.RUN.with_name("nli-calibration-20261130-v1")
LINKS = score.SCORE/"links.remote.json"
PLAN = SOURCE/"plan.remote.json"
PREDICTIONS = SOURCE/"predictions.remote.json"
SHORTLIST = score.RUN.name == "nli-shortlist-judge-20261130-v1"


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    plan = score.load(PLAN)
    rubric = load_rubric()
    predictions = score.load(PREDICTIONS) if SHORTLIST else []
    rng = random.Random(2026113005)
    groups, links, packets = [], {}, {}
    for i,row in enumerate(plan["pairs"]):
        if row["partition"]!="evaluate":
            continue
        negatives = [(False,a) for a in row["negative"][:5]]
        for kind, items in enumerate((negatives, [*negatives[:4], (True,row["positive"])])):
            items = items.copy()
            if SHORTLIST:
                rec = predictions[i]
                assert rec["target"] == row["target"] and rec["negative"] == row["negative"]
                scores = rec["negative_scores"][:5] if kind==0 else [
                    *rec["negative_scores"][:4],rec["positive_score"]]
                order = sorted(range(len(items)),key=lambda j:(-scores[j],j))[:3]
                items = [items[j] for j in order]
            rng.shuffle(items)
            good = next((j for j,(label,_) in enumerate(items) if label),None)
            ident = score.digest(["pooled-nli",i,kind])[:24]
            links[ident] = {"index":i,"target":kind,"witness":good}
            ref = row["target"]
            groups.append({"question":"Does an argument express the stated reference claim?",
                           "texts":[text for _,text in items],
                           "cases":[{"id":ident,"reference":ref,"requirements":{"0":ref}}]})
    rng.shuffle(groups)
    for i in range(0,len(groups),8):
        label=f"{i//8:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        batch=groups[i:i+8]
        score.save(path,score.packet(batch,rubric))
        packets[label]={"sha256":score.sha(path),"cases":len(batch)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"links_sha256":score.sha(LINKS),
               "plan_sha256":score.sha(PLAN),
               "predictions_sha256":score.sha(PREDICTIONS) if SHORTLIST else None,"code_sha256":score.sha(Path(score.__file__)),"packets":packets})
    print(json.dumps({"held_out_sets":len(links),"packets":len(packets)}))


def aggregate():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    manifest=score.load(score.SCORE/"manifest.json")
    assert manifest["links_sha256"]==score.sha(LINKS) and manifest["plan_sha256"]==score.sha(PLAN)
    if SHORTLIST:
        assert manifest["predictions_sha256"]==score.sha(PREDICTIONS)
    links=score.load(LINKS)
    current={}
    for label,spec in manifest["packets"].items():
        path=score.SCORE/"requests"/f"{label}.json"
        assert score.sha(path)==spec["sha256"]
        results=score.SCORE/"responses"
        grades=score.load(results/f"{label}.validated.remote.json")["grades"]
        response=score.load(results/f"{label}.first.remote.json")
        try:
            found={r["id"]:r.get("w") for r in rubric.obj(response["output"])["cases"]}
        except (ValueError, TypeError, KeyError):
            assert "F" not in grades.values()
            found={}
        for item in score.load(path)["groups"]:
            c,=item["cases"]
            cid=c["id"]
            grade=grades[cid]
            raw=links[cid]
            true_witness=False
            if grade=="F" and raw["witness"] is not None:
                start,end=map(str,found[cid])
                w=item["source_answers"][raw["witness"]]
                true_witness=start in w and end in w
            current[cid]={**raw,"grade":grade,"correct_witness":true_witness}
    assert current.keys()==links.keys()
    rows=score.load(SOURCE/"predictions.remote.json")
    cut=score.load(SOURCE/"aggregate.json")["validation"]["5"]["threshold"]
    pooled=defaultdict(int)
    for v in current.values():
        row=rows[v["index"]]
        neg=row["negative_scores"][:5]
        selected=[]
        if v["target"]:
            selected.append(("correct_witness", v["correct_witness"],
                             row["positive_score"]>=cut and row["positive_score"]>max(neg[:4])))
            selected.append(("positive_pool", v["grade"]=="F",max(row["positive_score"],*neg[:4])>=cut))
        else:
            selected.append(("false_full",v["grade"]=="F",max(neg)>=cut))
        for label,llm,nli in selected:
            for name,value in (("llm",llm),("nli",nli),("both",llm and nli)):
                pooled[label,name]+=value
    print(json.dumps({"pairs":len(current)//2,"counts":{"/".join(k):v for k,v in sorted(pooled.items())},
                         "unresolved_pool_count":sum(v["grade"]=="U" for v in current.values()),
                         "candidates_shown":3 if SHORTLIST else 5,
                         "positive_witness_available":sum(v["witness"] is not None for v in current.values())}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()
