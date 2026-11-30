"""Use frozen reference IDs to compare archived independent and fresh solo evidence."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

import run
import score

OLD = run.SOURCE / "scoring"
LINKS = score.SCORE / "links.remote.json"
ARMS = ("independent","solo")


def frame():
    by_fold = defaultdict(dict)
    for r in score.load(score.FRAME)["references"]:
        by_fold[r["fold"]][r["id"]] = r
    return by_fold


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest()==score.CRITERION_SHA
    path=run.RUN/"plan.remote.json"
    plan=run.load(path)
    assert all(run.file_digest(run.RUN/f)==sha for f,sha in plan["hashes"].items())
    assert not plan["reserved_questions_opened"]
    refs=frame()
    maps=score.load(score.MAPS)
    pending,links=[],[]
    for cell in plan["cells"]:
        family,fold,rep=(cell[k] for k in ("family","fold","rep"))
        doc=run.load(run.RUN/f"pair-{family}-{fold}-{rep}.remote.json")
        assert doc["plan_sha256"]==run.file_digest(path)
        assert all(r["issue"]==cell["issue"] for r in refs[fold].values())
        solo=doc["solo"]
        used=sum(t["output_tokens"]+t["input_tokens"] for t in solo)
        assert used+doc["remaining"]==run.CEILING
        expense={arm:{metric:sum(x[metric] for x in evidence)
                       for metric in ("input_tokens","output_tokens")}
                  for arm,evidence in (("independent",cell["independent"]),("solo",solo))}
        keys=[]
        for turn,text in enumerate(t["text"] for t in solo):
            key=score.digest([family,fold,rep,turn,text])
            keys.append(key)
            cases=[]
            for ref,r in refs[fold].items():
                m=maps[ref]
                assert m["valid"] and not m["unresolved"]
                cases.append({"id":score.digest([key,ref])[:24],"reference":r["reference"],
                     "requirements":{str(i):v["t"] for i,v in enumerate(m["map"]["required"])}})
            pending.append((key,{"texts":[text],"question":cell["question"],"cases":cases},
                         dict(zip((r["id"] for r in cases),refs[fold],strict=True))))
        links.append({"family":family,"fold":fold,"rep":rep,"solo_keys":keys,
                      "solo_turns":len(solo),"expense":expense})
    random.Random(run.SEED).shuffle(pending)
    packets={}
    for index,(key,group,aliases) in enumerate(pending):
        label=f"{index:03d}"
        path=score.SCORE/"requests"/(label+".json")
        score.save(path,score.packet([group],rubric))
        packets[label]={"sha256":score.sha(path),"cases":len(aliases),"refs":aliases,"key":key}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"packets":packets,
        "code_sha256":score.sha(Path(score.__file__)),"links_sha256":score.sha(LINKS),
        "reserved_questions_opened":False})
    print(json.dumps({"packets":len(packets),"pairs":len(links)}))


def chunks(root, key_field, ref_field):
    manifest=score.load(root/"manifest.json")
    assert score.sha(root/"links.remote.json")==manifest["links_sha256"]
    bank={}
    for label,meta in manifest["packets"].items():
        if label=="check":
            continue
        path=root/"requests"/(label+".json")
        assert score.sha(path)==meta["sha256"]
        group,=score.load(path)["groups"]
        aliases=meta[ref_field] if ref_field=="refs" else dict(zip(meta["case_ids"],meta[ref_field],strict=True))
        grades=score.load(root/"responses"/(label+".validated.remote.json"))["grades"]
        assert grades.keys()==aliases.keys()
        bank[meta[key_field]]={
            "grades":{aliases[c]:g for c,g in grades.items()},
            "cases":{aliases[c["id"]]:c for c in group["cases"]},
            "texts":["".join(a.values()) for a in group["source_answers"]],
            "question":group["question"],
        }
    return bank


def data(root=None):
    root=score.SCORE if root is None else root
    old=chunks(OLD,"chunk_key","reference_ids")
    new=chunks(root,"key","refs")
    archived={(r["family"],r["fold"],r["repetition"]):r["chunk_keys"]
              for r in score.load(OLD/"links.remote.json")
              if r["policy"]=="standpoint" and r["checkpoint"]==10}
    f=frame()
    pairs={}
    for row in score.load(root/"links.remote.json"):
        key=tuple(row[k] for k in ("family","fold","rep"))
        remap={r["reference_id"]:ref for ref,r in f[row["fold"]].items()}
        assert len(remap)==len(f[row["fold"]])
        left=[old[c] for c in archived[key]]
        right=[new[c] for c in row["solo_keys"]]
        assert all(c["grades"].keys()==remap.keys() for c in left)
        assert all(c["grades"].keys()==f[row["fold"]].keys() for c in right)
        pairs[key]={"meta":row,"sources":[left,right],
                    "grades":[[{remap[r]:g for r,g in c["grades"].items()} for c in left],
                              [c["grades"] for c in right]],
                    "cases":right[0]["cases"],"question":right[0]["question"]}
    assert len(pairs)==20
    return pairs


def pooled(chunks,ref,accepted):
    grades={row[ref] for row in chunks}
    return (True,True) if grades & accepted else (False,"U" in grades)


def estimate(pairs,accepted,overrides=None):
    per_question=defaultdict(list)
    overrides=overrides or {}
    for key,row in sorted(pairs.items()):
        refs=row["grades"][0][0]
        values=Counter()
        for ref in refs:
            a,b=((False,True) if (key,i,ref) in overrides else pooled(row["grades"][i],ref,accepted)
                 for i in range(2))
            for name,pair in (("independent",a),("solo",b),("difference",(a[0]-b[1],a[1]-b[0])),
                               ("independent_only",(a[0] and not b[1],a[1] and not b[0])),
                               ("solo_only",(b[0] and not a[1],b[1] and not a[0]))):
                for i,x in enumerate(pair):
                    values[name,i]+=x
        per_question[key[:2]].append({name:[100*values[name,i]/len(refs) for i in range(2)]
                       for name in ("independent","solo","difference","independent_only","solo_only")})
    fam=defaultdict(list)
    for (family,fold),reps in sorted(per_question.items()):
        fam[family].append({"fold":fold,**{name:[mean(r[name][i] for r in reps) for i in range(2)]
                    for name in reps[0]}})
    return {family:{"by_question":rows,"mean":{name:[mean(r[name][i] for r in rows) for i in range(2)]
            for name in per_question[family,0][0]}} for family,rows in fam.items()}


def summarize():
    pairs=data()
    print(json.dumps({"full":estimate(pairs,{"F"}),"full_or_partial":estimate(pairs,{"F","P"}),
          "expenditure":[{k:v for k,v in row["meta"].items() if k!="solo_keys"} for row in pairs.values()],
          "reserved_questions_opened":False}))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[parser.parse_args().operation]()
