"""Retrospective comparison of solo spend against fixed-order independent prefixes."""
import argparse
import json
from pathlib import Path
import random
from statistics import mean
import sys

import score

SOURCE=score.RUN.parent/"compact-brainstorming-20261127-v1"
sys.path.insert(0,str(SOURCE))
import analysis
import run

LINKS=score.SCORE/"prefix-links.remote.json"


def prepare():
    sys.path.insert(0,str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    plan=score.load(SOURCE/"plan.remote.json")
    refs=analysis.frame()
    maps=score.load(score.MAPS)
    pending, links = [], []
    for cell in plan["cells"]:
        fam,fold,rep=(cell[k] for k in ("family","fold","rep"))
        pair=score.load(SOURCE/f"pair-{fam}-{fold}-{rep}.remote.json")
        assert pair["plan_sha256"]==score.sha(SOURCE/"plan.remote.json")
        solo_tokens=run.CEILING-pair["remaining"]
        used,k=0,0
        for event in cell["independent"]:
            cost=event["input_tokens"]+event["output_tokens"]
            if used+cost>solo_tokens:
                break
            used+=cost
            k+=1
        assert k>0
        # Exact five- and ten-answer subsets can be retrieved from the archive.
        reuse = 10 if k==10 else 5 if k>=5 else 0
        extra=cell["independent"][reuse:k]
        key=None
        if extra:
            texts=[row["text"] for row in extra]
            key=score.digest([fam,fold,rep,reuse,k])
            cases=[]
            aliases={}
            for ref,r in refs[fold].items():
                req=maps[ref]
                assert req["valid"] and not req["unresolved"]
                cid=score.digest([key,ref])[:24]
                cases.append({"id":cid,"reference":r["reference"],
                   "requirements":{str(i):v["t"] for i,v in enumerate(req["map"]["required"])}})
                aliases[cid]=ref
            pending.append((key,{"question":cell["question"],"texts":texts,"cases":cases},aliases))
        links.append({"key":[fam,fold,rep],"prefix":k,"reuse":reuse,"extra":key,
                      "prefix_tokens":used,"solo_tokens":solo_tokens})
    random.Random(2026112727).shuffle(pending)
    packets={}
    for i,(key,g,aliases) in enumerate(pending):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path,score.packet([g],rubric))
        packets[label]={"key":key,"refs":aliases,"cases":len(aliases),"sha256":score.sha(path)}
    score.save(LINKS,links)
    score.save(score.SCORE/"manifest.json",{"model":score.MODEL,"code_sha256":score.sha(Path(score.__file__)),
        "packets":packets,"links_sha256":score.sha(LINKS),"reserved_questions_opened":False})
    print(json.dumps({"packets":len(packets),"paired_prefixes":len(links)}))


def summarize():
    pairs=analysis.data(SOURCE/"scoring")
    manifest=score.load(score.SCORE/"manifest.json")
    assert score.sha(LINKS)==manifest["links_sha256"]
    archived_links=score.load(analysis.OLD/"links.remote.json")
    existing={(r["family"],r["fold"],r["repetition"],r["checkpoint"]):r["chunk_keys"]
              for r in archived_links if r["policy"]=="standpoint"}
    archived=analysis.chunks(analysis.OLD,"chunk_key","reference_ids")
    f=analysis.frame()
    extra={}
    for label,d in manifest["packets"].items():
        grades=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")["grades"]
        assert grades.keys()==d["refs"].keys()
        extra[d["key"]]={d["refs"][c]:g for c,g in grades.items()}
    metadata=score.load(LINKS)
    for row in metadata:
        key=tuple(row["key"])
        pieces=[]
        if row["reuse"]:
            remap={r["reference_id"]:ref for ref,r in f[key[1]].items()}
            pieces=[{remap[r]:g for r,g in archived[c]["grades"].items()}
                    for c in existing[key+(row["reuse"],)]]
        if row["extra"] is not None:
            pieces.append(extra[row["extra"]])
        assert pieces and all(ch.keys()==f[key[1]].keys() for ch in pieces)
        pairs[key]["grades"][0]=pieces
    print(json.dumps({"full":analysis.estimate(pairs,{"F"}),
         "full_or_partial":analysis.estimate(pairs,{"F","P"}),"spend":metadata,
         "reserved_questions_opened":False}))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[parser.parse_args().operation]()
