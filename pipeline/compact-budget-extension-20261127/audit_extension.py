"""Blind the paired all-briefs contrast after extending the solo budget."""
import argparse
import importlib.util
import sys

import score

BASE=score.RUN.parent
EXT=BASE/"compact-budget-extension-20261127-v1"
COMPACT=BASE/"compact-brainstorming-20261127-v1"
sys.path.insert(0,str(COMPACT))
import analysis

original=analysis.data


def data(_):
    pairs=original(COMPACT/"scoring")
    scoring=EXT/"scoring"
    m=score.load(scoring/"manifest.json")
    links=scoring/"links.remote.json"
    assert m["links_sha256"]==score.sha(links)
    bank=analysis.chunks(scoring,"key","refs")
    for row in score.load(links):
        family,fold,rep=key=tuple(row["key"])
        pair=pairs[key]
        receipt=score.load(EXT/f"pair-{family}-{fold}-{rep}.remote.json")
        assert receipt["used"]==row["solo_used"]
        pair["grades"][1].extend(bank[k]["grades"] for k in row["keys"])
        if receipt["extra"]:
            pair["sources"][1].append({"texts":[t["text"] for t in receipt["extra"]]})
    return pairs


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("prepare","summarize"))
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location("prior_audit",BASE/"compact-brainstorming-audit-20261127-v1"/"audit.py")
    audit=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    audit.SEED=2026112759
    audit.analysis.data=data
    {"prepare":audit.prepare,"summarize":audit.summarize}[a.operation]()
