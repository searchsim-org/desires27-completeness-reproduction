"""Audit the full-position differences behind the extended solo contrast."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys

import measure
import run
import score
from wildscope_measure import solo_parts

CHEAP = score.RUN.name == "cheap-route-audit-20261130-v1"
EQUAL = score.RUN.with_name("cheap-route-20261130-v1" if CHEAP else "equal-spend-20261130-v1")
LINKS = score.SCORE / "links.remote.json"
ARMS = ("society","solo")


def primary():
    baseline = measure.load_baseline()
    root = EQUAL / "scoring"
    manifest = score.load(root/"manifest.json")
    if CHEAP:
        arm_votes=defaultdict(dict)
        for label,item in manifest["packets"].items():
            grades=score.load(root/"responses"/f"{label}.validated.remote.json")["grades"]
            assert grades.keys()==item["ids"].keys()
            arm_votes[item["thread"],item["arm"]].update({item["ids"][k]:v for k,v in grades.items()})
        output={}
        for i in range(12):
            initial=baseline[i,"initial"]
            output[i]={"initial":initial, **{a:arm_votes[i,a] or dict.fromkeys(initial,"A") for a in ARMS}}
        return output
    extra = defaultdict(lambda:defaultdict(list))
    for label, item in manifest["packets"].items():
        votes = score.load(root/"responses"/f"{label}.validated.remote.json")["grades"]
        assert votes.keys()==item["ids"].keys()
        for cid,g in votes.items():
            extra[item["thread"]][item["ids"][cid]].append(g)
    posted={}
    for i in range(12):
        solo=baseline[i,"solo"]
        pooled={k:max([g,*extra[i][k]],key=("A","P","U","F").index) for k,g in solo.items()}
        posted[i]={"initial":baseline[i,"initial"],"society":baseline[i,"informed"],"solo":pooled}
    return posted


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric=load_rubric()
    old=score.load(run.SOURCE/"plan.remote.json")
    refs={tuple(r["key"]):r["reference_summary"] for r in score.load(measure.REFERENCE_DATA)["references"]}
    posts=primary()
    rng=random.Random(2026113006)
    pending,links,manifest=[],{},{}
    for i,row in enumerate(old["development"]):
        file=f"thread-{i:02d}.remote.json"
        original=score.load(run.SOURCE/file)
        continuation=score.load(EQUAL/file)
        assert continuation["plan_sha256"]==score.sha(EQUAL/"plan.remote.json")
        assert not continuation["replication_opened"]
        if CHEAP:
            texts={a:[x["text"] for x in continuation["arms"][a]["answers"] if x["text"]] for a in ARMS}
        else:
            texts={"society":[x["text"] for x in original["arms"]["informed"]["answers"]],
                   "solo":solo_parts(original["arms"]["solo"]["answers"][0]["text"])+[
                      p for x in continuation["extra"] if x["text"] for p in run.parts(x["text"])]}
        case=posts[i]
        chosen,misses=[],[]
        for k,g in sorted(case["initial"].items()):
            if g in {"F","U"}:
                continue
            both=tuple(case[a][k] for a in ARMS)
            if both.count("F")==1 and "U" not in both:
                chosen.append((k,ARMS[both.index("F")]+"_only"))
            elif all(v in {"A","P"} for v in both):
                misses.append((k,"neither"))
        chosen.extend(rng.sample(misses,min(2,len(misses))))
        for arm in ARMS:
            rng.shuffle(texts[arm])
            for j in range(0,len(texts[arm]),5):
                cases=[]
                for k,stratum in chosen:
                    cid=score.digest([score.RUN.name,i,arm,k,j])[:24]
                    ref=refs[row["domain"],row["id"],k]
                    cases.append({"id":cid,"reference":ref,"requirements":{"0":ref}})
                    links[cid]={"thread":i,"arm":arm,"cluster":k,"stratum":stratum}
                if cases:
                    rng.shuffle(cases)
                    pending.append({"question":row["question"],"texts":texts[arm][j:j+5],"cases":cases})
    rng.shuffle(pending)
    for i,g in enumerate(pending):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        manifest[label]={"sha256":score.sha(path),"cases":len(g["cases"])}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"code_sha256":score.sha(Path(score.__file__)),
                  "links_sha256":score.sha(LINKS),"packets":manifest,"replication_opened":False})
    print(json.dumps({"packets":len(pending),"paired_positions":len({(x["thread"],x["cluster"]) for x in links.values()})}))


def aggregate():
    manifest=score.load(score.SCORE/"manifest.json")
    assert manifest["links_sha256"]==score.sha(LINKS)
    links=score.load(LINKS)
    seen, panel=set(),defaultdict(set)
    strata={}
    for p in manifest["packets"]:
        votes=score.load(score.SCORE/"responses"/f"{p}.validated.remote.json")["grades"]
        assert not (seen & votes.keys())
        seen.update(votes)
        for cid,g in votes.items():
            r=links[cid]
            key=r["thread"],r["arm"],r["cluster"]
            panel[key].add(g)
            strata[key]=r["stratum"]
    assert seen==links.keys()
    previous=primary()
    movements=Counter()
    for (i,a,k),grades in panel.items():
        old=previous[i][a][k]
        new=max(grades,key=("A","P","U","F").index)
        movements[strata[i,a,k],a,old,new]+=1
        if new!=old:
            previous[i][a][k]="U"
    supported=measure.supported_targets()
    old=score.load(run.SOURCE/"plan.remote.json")
    rows=[]
    for i,item in enumerate(old["development"]):
        v=previous[i]
        targets={"all":list(v["initial"]),"supported":sorted(supported[item["domain"],item["id"]])}
        rows.append({label:{name:measure.contrast(keys,v["initial"],v["society"],v["solo"],defaultdict(list),want)
         for name,want in (("full",{"F"}),("full_or_partial",{"F","P"}))} for label,keys in targets.items()})
    out={label:{metric:[mean(r[label][metric][i] for r in rows) for i in (0,1)]
         for metric in ("full","full_or_partial")} for label in ("all","supported")}
    name="society_minus_solo_pp" if CHEAP else "society_minus_extended_solo_pp"
    print(json.dumps({name:out,
       "reviewed_positions":len({(i,k) for i,_,k in panel}),
       "transitions":[[*k,v] for k,v in sorted(movements.items())],"replication_opened":False}))


if __name__=="__main__":
    {"prepare":prepare,"aggregate":aggregate}[sys.argv[1]]()
