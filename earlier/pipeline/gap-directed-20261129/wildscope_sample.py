"""Freeze a reproducible external split, emitting only aggregate metadata."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parents[1]/"frontier-followup-20261117"/"wildscope"/"final"
EXCLUDE={"t3_abm750","t3_abjwip"}
DOMAINS=("AmItheAsshole","AskEconomics","PoliticalDiscussion")
CARD="gap-directed-wildscope-20261129-v1"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    assert all((SOURCE/s).is_dir() for s in DOMAINS)
    eligible=defaultdict(list)
    counts=defaultdict(Counter)
    excluded_prior=set()
    for domain in DOMAINS:
        for p in sorted((SOURCE/domain/"opinions").glob("*.csv")):
            counts[domain]["opinion_files"]+=1
            if p.stem in EXCLUDE:
                excluded_prior.add(p.stem)
                counts[domain]["old_pilot"]+=1
                continue
            c=SOURCE/domain/"clustersummaries"/(p.stem+"_clusters.json")
            if not c.is_file():
                counts[domain]["no_clusters"]+=1
                continue
            with p.open(newline="") as f:
                row=next(csv.DictReader(f),None)
            groups=json.loads(c.read_text())
            if not row or not isinstance(groups,list) or not 2<=len(groups)<=80:
                counts[domain]["reference_count"]+=1
                continue
            if any(not isinstance(g,dict) or not g.get("summary") or "id" not in g for g in groups):
                counts[domain]["unusable_clusters"]+=1
                continue
            if len({str(g["id"]) for g in groups})!=len(groups):
                counts[domain]["duplicate_cluster_ids"]+=1
                continue
            text=str(row.get("submission_title") or "")+"\n"+str(row.get("submission_selftext") or "")
            if not 20<=len(text)<=6000:
                counts[domain]["question_length"]+=1
                continue
            eligible[domain].append({"id":p.stem,"opinion_file":str(p.relative_to(SOURCE)),
               "clusters_file":str(c.relative_to(SOURCE)),"cluster_count":len(groups)})
    assert excluded_prior==EXCLUDE
    split={}
    for domain in DOMAINS:
        pool=sorted(eligible[domain],key=lambda p:sha256(f"{CARD}/{domain}/{p['id']}".encode()).digest())
        assert len(pool)>=44
        split[domain]={"development":pool[:4],"replication":pool[4:44]}
        counts[domain]["eligible"]=len(pool)
    frozen={"tag":CARD,"excluded_old_pilot":sorted(EXCLUDE),"source":str(SOURCE),
            "selection_code_sha256":sha(Path(__file__)),"split":split,"released_to_generation":False}
    manifest=ROOT/"sample.remote.json"
    if manifest.exists():
        assert json.loads(manifest.read_text())==frozen
    else:
        with manifest.open("x") as f:
            json.dump(frozen,f,indent=2)
    print(json.dumps({"source_counts":counts,"development_questions":12,"replication_questions":120,
                       "replication_per_domain":40,"manifest_sha256":sha(manifest),
                       "released_to_generation":False,"previous_pilot_excluded":2},indent=2))


if __name__=="__main__":
    main()
