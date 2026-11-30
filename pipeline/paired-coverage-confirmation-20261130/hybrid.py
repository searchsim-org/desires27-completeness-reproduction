"""Calibrate a candidate-level evidence check conditional on a paired LLM full match."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

import score

ROOT=score.RUN
CONTROL=ROOT/"scoring"
MODEL=ROOT.with_name("nli-calibration-20261130-v1")/"model"
SEED=2026113026


def gather():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    manifest=score.load(CONTROL/"manifest.json")
    labels=score.load(CONTROL/"links.remote.json")
    rows=[]
    for p,entry in sorted(manifest["packets"].items()):
        path=CONTROL/"requests"/f"{p}.json"
        assert score.sha(path)==entry["sha256"]
        root=CONTROL/"responses"
        grades=score.load(root/f"{p}.validated.remote.json")["grades"]
        records={r["id"]:r for r in rubric.obj(score.load(root/f"{p}.first.remote.json")["output"])["cases"]}
        for g in score.load(path)["groups"]:
            c,=g["cases"]
            cid=c["id"]
            row=labels[cid]
            grade=grades[cid]
            witness=None
            if grade=="F":
                start,end=map(str,records[cid]["w"])
                matches=[i for i,s in enumerate(g["source_answers"]) if start in s and end in s]
                i,=matches
                span=g["source_answers"][i]
                chosen="".join(span[str(k)] for k in range(int(start),int(end)+1)).strip()
                witness={"text":chosen,"reference":c["reference"],"decoys":g["nearby_reference_positions"]}
            rows.append({**row,"raw_grade":grade,"correct_witness":witness is not None and i==row["witness"],
                         "witness_content":witness})
    assert len(rows)==len(labels)
    return rows


def predict(rows, *, max_length_check=False):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    device="cuda" if torch.cuda.is_available() else "cpu"
    if device=="cpu":
        torch.set_num_threads(8)
    tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(MODEL,local_files_only=True).eval().to(device)
    idx,=(i for i,v in model.config.id2label.items() if v.lower()=="entailment")
    inputs=[]
    for item in rows:
        w=item["witness_content"]
        if w:
            targets=[w["reference"],*w["decoys"]]
            if max_length_check and any(len(tok.encode(w["text"],t))>512 for t in targets):
                item["witness_too_long"]=True
                continue
            inputs.extend((w["text"],t) for t in targets)
    p=[]
    for i in range(0,len(inputs),64):
        batch=inputs[i:i+64]
        tensors=tok([x[0] for x in batch],[x[1] for x in batch],padding=True,return_tensors="pt").to(device)
        assert tensors.input_ids.shape[1]<=512
        with torch.inference_mode():
            p.extend(model(**tensors).logits.softmax(-1)[:,idx].cpu().tolist())
    cursor=0
    for row in rows:
        w=row["witness_content"]
        if w and not row.get("witness_too_long"):
            n=len(w["decoys"])+1
            row["probability"]=p[cursor]
            row["margin"]=p[cursor]-max([0,*p[cursor+1:cursor+n]])
            cursor+=n
        else:
            row["probability"]=row["margin"]=-2
    assert cursor==len(p)


def evaluate(rows,metric,cut):
    seen=defaultdict(dict)
    c=Counter()
    by_topic=defaultdict(list)
    for r in rows:
        hit=r[metric]>=cut
        c[r["kind"],r["side"],"n"]+=1
        c[r["kind"],r["side"],"F"]+=hit
        c[r["kind"],r["side"],"correct"]+=hit and r["correct_witness"]
        if r["kind"]=="placebo":
            seen[r["topic"],r["pair"]][r["side"]]=hit
    for (topic,_),a in seen.items():
        by_topic[topic].append(int(a[1])-int(a[0]))
    p=[v for values in by_topic.values() for v in values]
    n=len(seen)
    rng=random.Random(SEED)
    choices=sorted(by_topic)
    samples=[]
    for _ in range(2000):
        values=[x for t in rng.choices(choices,k=len(choices)) for x in by_topic[t]]
        samples.append(100*sum(values)/len(values))
    return {"targets":n,"topics":len(choices),
            "false_full":c["placebo",0,"F"]+c["placebo",1,"F"],
            "positive_full":c["insert",1,"F"],"correct_witness":c["insert",1,"correct"],
            "placebo_pp":100*sum(p)/n,"placebo_bootstrap_pp":[sorted(samples)[50],sorted(samples)[1949]]}


def eligible(result):
    n=result["targets"]
    return result["false_full"]<=.05*2*n and abs(result["placebo_pp"])<2


def main():
    rows=gather()
    predict(rows)
    topics=sorted({r["topic"] for r in rows},key=lambda t:sha256(f"{SEED}/{t}".encode()).digest())
    fit_topics=set(topics[:len(topics)//2])
    fit=[r for r in rows if r["topic"] in fit_topics]
    hold=[r for r in rows if r["topic"] not in fit_topics]
    grids={"probability":(0,.1,.2,.3,.4,.5,.6,.7,.8,.9,.95,.98,1.01),
           "margin":(-1,-.5,-.25,-.1,0,.1,.25,.5,.75,1.01)}
    trials=[(evaluate(fit,k,t),k,t) for k,v in grids.items() for t in v]
    best,k,t=max(
        ((a,b,c) for a,b,c in trials if eligible(a)),
        key=lambda x:(x[0]["correct_witness"],-x[0]["false_full"],x[1]=="probability",x[2]))
    test=evaluate(hold,k,t)
    accepted=eligible(test) and test["correct_witness"]>=.45*test["targets"]
    result={"metric":k,"cutoff":t,"calibration":best,"held_out":test,
            "raw_held_out":evaluate(hold,"probability",0),
            "preliminary_screen_passed":accepted,
            "replication_opened":False}
    score.save(ROOT/"hybrid-predictions.remote.json",rows)
    score.save(ROOT/"hybrid-aggregate.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    main()
