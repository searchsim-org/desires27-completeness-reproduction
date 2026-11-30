"""Compare the frozen rubric against released human rating extremes on development only."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import sys

import score

BASE=score.RUN.parents[1]
PRIMARY=score.RUN.with_name("gap-directed-20261129-v1")
GOLD=score.SCORE/"human-labels.remote.json"
SEED=2026112910


def prepare():
    import pyarrow.parquet as pq
    data=BASE/"audit-20261009-01/data/prolific_with_clusters_kmeans_merged_public.parquet"
    plan=score.load(PRIMARY/"plan.remote.json")
    assert not plan["reserved_questions_opened"]
    questions={row["question"]:row["fold"] for row in plan["cells"]}
    assert len(questions)==5
    fields=["user","question","freeresponse","model","representation_rating","llm_response"]
    rows=pq.read_table(data,columns=fields,filters=[("question","in",list(questions))]).to_pylist()
    assert {row["question"] for row in rows}==questions.keys()
    choices=defaultdict(list)
    for row in rows:
        if row["representation_rating"] not in {1,2,4,5}:
            continue
        if any(not isinstance(row[k],str) or not row[k].strip() for k in ("freeresponse","llm_response")):
            continue
        sign="high" if row["representation_rating"]>=4 else "low"
        choices[questions[row["question"]],sign].append(row)
    rng=random.Random(SEED)
    selected=[]
    for (fold,sign),pool in sorted(choices.items()):
        pool.sort(key=lambda r:(str(r["user"]),str(r["model"]),str(r["representation_rating"])))
        rng.shuffle(pool)
        used=set()
        for row in pool:
            if row["user"] in used:
                continue
            used.add(row["user"])
            selected.append((fold,sign,row))
            if len(used)==10:
                break
        assert 8<=len(used)<=10
    assert all((q,sign) in choices for q in range(5) for sign in ("high","low"))
    assert 80<=len(selected)<=100
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    rng.shuffle(selected)
    groups,truth,packets=defaultdict(list),{},{}
    for i,(fold,sign,row) in enumerate(selected):
        case=score.digest([SEED,i])[:24]
        ref=row["freeresponse"]
        groups[fold,row["model"],row["llm_response"]].append(
          {"id":case,"reference":ref,"requirements":{"0":ref}})
        truth[case]={"fold":fold,"label":sign,"rating":row["representation_rating"]}
    pending=list(groups.items())
    rng.shuffle(pending)
    question_by_fold={v:k for k,v in questions.items()}
    for start in range(0,len(pending),4):
        group=[{"texts":[answer],"cases":cases,"question":question_by_fold[fold]}
               for (fold,_,answer),cases in pending[start:start+4]]
        label=f"{start//4:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet(group,rubric))
        packets[label]={"sha256":score.sha(path),"cases":sum(len(g["cases"]) for g in group)}
    score.save(GOLD,truth)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"code_sha256":score.sha(Path(score.__file__)),
               "gold_sha256":score.sha(GOLD),"packets":packets,"reserved_questions_opened":False})
    print(json.dumps({"human_rating_cases":len(truth),"packets":len(packets),"questions":len(questions)}))


def aggregate():
    manifest=score.load(score.SCORE/"manifest.json")
    assert score.sha(GOLD)==manifest["gold_sha256"]
    truth=score.load(GOLD)
    labels={}
    for p in manifest["packets"]:
        votes=score.load(score.SCORE/"responses"/f"{p}.validated.remote.json")["grades"]
        assert not labels.keys()&votes.keys()
        labels.update(votes)
    assert labels.keys()==truth.keys()
    by_label=defaultdict(Counter)
    by_fold=defaultdict(Counter)
    for id,g in labels.items():
        d=truth[id]
        by_label[d["label"]][g]+=1
        by_fold[d["fold"],d["label"]][g]+=1
    print(json.dumps({"human_ratings":len(truth),"high_is":"4-5","low_is":"1-2","judge":score.MODEL,
         "counts":by_label,"by_question":[{"fold":q,"rating":l,"counts":c} for (q,l),c in sorted(by_fold.items())],
         "proxy":"respondent representation rating for released answers, not claim-level ground truth",
         "reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","aggregate"))
    {"prepare":prepare,"aggregate":aggregate}[p.parse_args().operation]()
