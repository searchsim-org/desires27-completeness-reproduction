"""Blind fresh continuation chunks and compare the three strategies."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import random
from statistics import mean
import sys

import run
import score

LINKS=score.SCORE/"links.remote.json"
COMPARATORS=("private","solo")
CUTS=("budget","turn17")


def original(family):
    directory=run.ROOT/run.FAMILIES[family][0]
    spec=importlib.util.spec_from_file_location("matched_analysis",directory/"analysis.py")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Resolve the archive's canonical reference IDs to the same frame keys.
    frame=score.load(score.FRAME)["references"]
    aliases={r["reference_id"]:r["id"] for r in frame}
    assert len(aliases)==len(frame)
    starts={k:[{aliases[r]:v for r,v in c.items()} for c in chunks]
            for k,chunks in module.archived_grades().items()}
    links=directory/"scoring"/"links.remote.json"
    manifest=score.load(directory/"scoring"/"manifest.json")
    assert score.sha(links)==manifest["links_sha256"]
    arms={(d["fold"],d["rep"],d["arm"]):d for d in score.load(links)}
    return directory,module,starts,arms


def prepare():
    plan=score.load(run.RUN/"plan.remote.json")
    assert score.sha(Path(__file__))==plan["analysis"]
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    assert run.sha256(rubric.GRADE.encode()).hexdigest()==score.CRITERION_SHA
    frame=score.load(score.FRAME)["references"]
    maps=score.load(score.MAPS)
    rng=random.Random(2026112741)
    packets,pending,links={},[],[]
    for family,(folder,_,_) in run.FAMILIES.items():
        source=run.ROOT/folder
        source_plan=run.load(source/"plan.remote.json")
        assert score.sha(source/"plan.remote.json")==plan["families"][family]["plan"]
        for idx,c in enumerate(source_plan["cells"]):
            fold,rep=c["fold"],c["rep"]
            path=source/f"pair-{idx:02d}.remote.json"
            archived=run.load(path)["arms"]
            assert score.sha(path)==plan["families"][family]["pairs"][path.name]
            raw=run.load(run.RUN/f"pair-{family}-{idx:02d}.remote.json")
            assert raw["plan"]==score.sha(run.RUN/"plan.remote.json")
            turns=raw["turns"]
            assert turns[0]==archived["society"]["turns"][0]==archived["solo"]["turns"][0]
            assert len(archived["solo"]["turns"])==17
            tokens={a:{k:sum(t[k] for t in v) for k in ("input_tokens","output_tokens")}
                    for a,v in (("private",turns),("shared",archived["society"]["turns"]),
                                ("solo",archived["solo"]["turns"]))}
            assert sum(tokens["private"].values())+raw["unused"]==24000
            refs=[r for r in frame if r["fold"]==fold]
            assert refs and all(r["issue"]==c["issue"] for r in refs)
            keys=[]
            for rows in (turns[1:11],turns[11:17],turns[17:]):
                if not rows:
                    continue
                texts=[r["text"] for r in rows]
                key=score.digest([family,fold,rep,texts])
                keys.append(key)
                cases,ids=[],{}
                for r in refs:
                    ref=r["id"]
                    m=maps[ref]
                    assert m["valid"] and not m["unresolved"]
                    cid=score.digest([key,ref])[:24]
                    ids[cid]=ref
                    cases.append({"id":cid,"reference":r["reference"],
                        "requirements":{str(i):x["t"] for i,x in enumerate(m["map"]["required"])}})
                rng.shuffle(texts)
                pending.append((key,ids,{"question":c["question"],"texts":texts,"cases":cases}))
            links.append({"family":family,"fold":fold,"rep":rep,"private_keys":keys,
                          "turns":{"private":len(turns),"shared":len(archived["society"]["turns"]),"solo":17},
                          "tokens":tokens})
    rng.shuffle(pending)
    for idx,(key,ids,g) in enumerate(pending):
        label=f"{idx:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        packets[label]={"sha256":score.sha(path),"cases":len(ids),"key":key,"ids":ids}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"packets":packets,
        "code_sha256":score.sha(Path(score.__file__)),"links_sha256":score.sha(LINKS),
        "reserved_questions_opened":False})
    print(json.dumps({"packets":len(packets),"pairs":len(links)}))


def load_chunks(path,id_field):
    manifest=score.load(path/"manifest.json")
    data={}
    for label,d in manifest["packets"].items():
        if label=="check":
            continue
        grades=score.load(path/"responses"/f"{label}.validated.remote.json")["grades"]
        ids=d[id_field]
        assert grades.keys()==ids.keys()
        data[d["key"]]={ids[k]:g for k,g in grades.items()}
    return data


def data(root=None):
    root=score.SCORE if root is None else root
    links=root/"links.remote.json"
    manifest=score.load(root/"manifest.json")
    assert score.sha(links)==manifest["links_sha256"]
    private=load_chunks(root,"ids")
    rows=defaultdict(dict)
    for link in score.load(links):
        rows[link["family"]][link["fold"],link["rep"]]=link
    result={}
    for family,local in rows.items():
        folder,_,starts,arms=original(family)
        bank=load_chunks(folder/"scoring","case_to_ref")
        for (fold,rep),row in local.items():
            society,solo=(arms[fold,rep,a] for a in ("society","solo"))
            first=set(society["full_chunks"]) & set(solo["full_chunks"])
            assert len(first)==1 and len(row["private_keys"])>=2
            joint=[bank[k] for k in first]
            by_cap={}
            for cut,keys in (("budget","full_chunks"),("turn17","matched_chunks")):
                by_cap[cut]={
                    "shared":[bank[k] for k in society[keys] if k not in first],
                    "solo":[bank[k] for k in solo[keys] if k not in first],
                    "private":[private[k] for k in (row["private_keys"] if cut=="budget" else row["private_keys"][:2])],
                }
            result[family,fold,rep]={"start":starts[fold,rep],"joint":joint,"by_cap":by_cap,"meta":row}
    assert len(result)==20
    return result


def possible(chunks,ref,accepted):
    labels={r[ref] for r in chunks}
    return [1] if labels&accepted else [0,1] if "U" in labels else [0]


def bounds(row,cut,arm,accepted,overrides,key):
    c=row["by_cap"][cut]
    starts=row["start"]
    refs=starts[0]
    sums=[0,0]
    for ref in refs:
        base=possible(starts+row["joint"],ref,accepted)
        left,right=([0,1] if (key,a,ref) in overrides else possible(c[a],ref,accepted)
                    for a in ("shared",arm))
        values=[(x-y)*(1-b) for b in base for x in left for y in right]
        sums[0]+=min(values)
        sums[1]+=max(values)
    return [100*v/len(refs) for v in sums]


def estimate(rows,cuts=CUTS,arms=COMPARATORS,metrics=("full","full_or_partial"),overrides=None):
    results={}
    for cut in cuts:
        for arm in arms:
            for metric in metrics:
                accepted={"F"} if metric=="full" else {"F","P"}
                per_family={}
                for family in run.FAMILIES:
                    means=[]
                    for q in range(5):
                        reps=[bounds(rows[family,q,rep],cut,arm,accepted,overrides or {},(family,q,rep))
                              for rep in (1,2)]
                        means.append([mean(r[i] for r in reps) for i in (0,1)])
                    per_family[family]={"question_pp":means,"mean_pp":[mean(m[i] for m in means) for i in (0,1)]}
                results[f"{cut}:{arm}:{metric}"]=per_family
    return results


def repeats(rows):
    by_family=defaultdict(list)
    for (family,fold,rep),r in rows.items():
        refs=r["start"][0]
        # Count each reference once per procedure. A repeated position must be full in
        # the exact same archive rubric at both the start and a later chunk.
        result={}
        for arm,chunks in r["by_cap"]["turn17"].items():
            result[arm]=[sum(all(possible(piece,ref,{"F"})==[1] for piece in (r["start"],chunks)) for ref in refs),
                         sum(all(1 in possible(piece,ref,{"F"}) for piece in (r["start"],chunks)) for ref in refs)]
        by_family[family].append(result)
    return {f:{arm:[mean(r[arm][i] for r in v) for i in (0,1)] for arm in v[0]}
            for f,v in by_family.items()}


def summarize():
    rows=data()
    print(json.dumps({"comparisons":estimate(rows),"repeated_initial_positions_at_17_turns":repeats(rows),
         "spend":[r["meta"] for r in rows.values()],"reserved_questions_opened":False}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[p.parse_args().operation]()
