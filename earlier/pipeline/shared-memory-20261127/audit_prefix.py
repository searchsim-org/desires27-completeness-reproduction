"""Independently audit compact brainstorming at actual spend."""
import argparse
import importlib.util
from pathlib import Path
import sys

import score

BASE=score.RUN.parent
COMPACT=BASE/"compact-brainstorming-20261127-v1"
SPEND=BASE/"compact-brainstorming-spend-20261127-v1"/"scoring"
sys.path.insert(0,str(COMPACT))
import analysis

original_data=analysis.data


def prefix_data(_):
    pairs=original_data(COMPACT/"scoring")
    m=score.load(SPEND/"manifest.json")
    source=SPEND/"prefix-links.remote.json"
    assert score.sha(source)==m["links_sha256"]
    saved=analysis.chunks(analysis.OLD,"chunk_key","reference_ids")
    links=score.load(analysis.OLD/"links.remote.json")
    archived={(r["family"],r["fold"],r["repetition"],r["checkpoint"]):r["chunk_keys"]
              for r in links if r["policy"]=="standpoint"}
    plan=score.load(COMPACT/"plan.remote.json")
    assert not plan["reserved_questions_opened"]
    cases={(c["family"],c["fold"],c["rep"]):c for c in plan["cells"]}
    f=analysis.frame()
    extra={}
    for label,d in m["packets"].items():
        packet=SPEND/"requests"/f"{label}.json"
        assert score.sha(packet)==d["sha256"]
        grades=score.load(SPEND/"responses"/f"{label}.validated.remote.json")["grades"]
        assert grades.keys()==d["refs"].keys()
        extra[d["key"]]={d["refs"][c]:g for c,g in grades.items()}
    for r in score.load(source):
        key=tuple(r["key"])
        archived_start=[]
        if r["reuse"]:
            remap={x["reference_id"]:ref for ref,x in f[key[1]].items()}
            archived_start=[{remap[ref]:g for ref,g in saved[c]["grades"].items()}
                            for c in archived[key+(r["reuse"],)]]
        if r["extra"] is not None:
            archived_start.append(extra[r["extra"]])
        assert archived_start and all(c.keys()==f[key[1]].keys() for c in archived_start)
        events=cases[key]["independent"][:r["prefix"]]
        assert sum(e["input_tokens"]+e["output_tokens"] for e in events)==r["prefix_tokens"]<=r["solo_tokens"]
        pairs[key]["grades"][0]=archived_start
        pairs[key]["sources"][0]=[{"texts":[e["text"] for e in events]}]
    return pairs


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation",choices=("prepare","summarize"))
    args=parser.parse_args()
    spec=importlib.util.spec_from_file_location("prior_audit",BASE/"compact-brainstorming-audit-20261127-v1"/"audit.py")
    audit=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    audit.SEED=2026112751
    audit.analysis.data=prefix_data
    {"prepare":audit.prepare,"summarize":audit.summarize}[args.operation]()
