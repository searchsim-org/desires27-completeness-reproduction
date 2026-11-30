"""Second-judge check of the continuation positions that determine the Qwen contrast."""
import argparse
from collections import Counter, defaultdict
import importlib
import json
from pathlib import Path
import random
from statistics import mean
import sys

import score

SOURCE = score.RUN.parent / "matched-start-20261127-v1"
ARMS = ("society", "solo")
QUOTAS = {"society_only": 20, "solo_only": 20, "partial": 10, "absent": 10}
SEED = 2026112706
LOCKED = score.SCORE / "sample.remote.json"


def data():
    sys.path.insert(0, str(SOURCE))
    analysis = importlib.import_module("analysis")
    reconcile = importlib.import_module("reconcile_ids")
    starts = reconcile.archived_grades()
    path = SOURCE / "scoring"
    manifest = score.load(path / "manifest.json")
    assert not manifest["reserved_questions_opened"]
    assert score.sha(path / "links.remote.json") == manifest["links_sha256"]
    chunks = {}
    for tag, metadata in manifest["packets"].items():
        packet = path / "requests" / (tag + ".json")
        assert score.sha(packet) == metadata["sha256"]
        group, = score.load(packet)["groups"]
        aliases = metadata["case_to_ref"]
        grades = score.load(path / "responses" / (tag + ".validated.remote.json"))["grades"]
        assert grades.keys() == aliases.keys()
        chunks[metadata["key"]] = ({
            aliases[cid]: val for cid, val in grades.items()}, group, aliases)
    arms = defaultdict(dict)
    for row in score.load(path / "links.remote.json"):
        arms[row["fold"], row["rep"]][row["arm"]] = row["full_chunks"]
    assert len(arms) == 10
    pairs = {}
    for key, assigned in arms.items():
        shared = set(assigned["society"]) & set(assigned["solo"])
        assert shared
        baseline = starts[key] + [chunks[x][0] for x in sorted(shared)]
        entries = {}
        for arm in ARMS:
            selected = [chunks[x] for x in assigned[arm] if x not in shared]
            assert selected
            ranks = [x[0] for x in selected]
            assert all(r.keys() == baseline[0].keys() for r in ranks+baseline)
            pooled = {ref: next(g for g in ("F", "U", "P", "A") if any(r[ref] == g for r in ranks))
                      for ref in baseline[0]}
            _, group, ids = selected[0]
            cases = {ids[c["id"]]: c for c in group["cases"]}
            texts = ["".join(blocks.values()) for _, group, _ in selected for blocks in group["source_answers"]]
            entries[arm] = {"grades": pooled, "question": group["question"], "cases": cases, "texts": texts}
        pairs[key] = {"start": starts[key], "joint": [chunks[x][0] for x in sorted(shared)],
                      "baseline": baseline, "entries": entries}
    return pairs, analysis


def sample(pairs, rng):
    buckets = defaultdict(list)
    for (fold, rep), pair in sorted(pairs.items()):
        baseline = pair["baseline"]
        a,b = (pair["entries"][arm]["grades"] for arm in ARMS)
        for ref in sorted(a):
            if any(row[ref] in {"F", "U"} for row in baseline) or "U" in (a[ref],b[ref]):
                continue
            left,right=a[ref],b[ref]
            if (left,right) == ("F","F"):
                continue
            stratum = ("society_only" if left == "F" else "solo_only" if right == "F"
                       else "partial" if "P" in (left,right) else "absent")
            buckets[stratum, fold].append((rep, ref))
    selected = defaultdict(list)
    counts = []
    for stratum, quota in QUOTAS.items():
        sizes = {q:min(quota//5, len(buckets[stratum,q])) for q in range(5)}
        while sum(sizes.values()) < quota:
            available = [q for q in sizes if sizes[q] < len(buckets[stratum,q])]
            if not available:
                break
            sizes[min(available, key=lambda q:(sizes[q],q))] += 1
        for q,n in sizes.items():
            pool = buckets[stratum,q]
            counts.append({"fold":q,"stratum":stratum,"available":len(pool),"sampled":n})
            for rep,ref in rng.sample(pool,n):
                selected[q,rep].append((stratum,ref))
    return selected, counts


def prepare():
    assert not LOCKED.exists()
    pairs, _ = data()
    rng = random.Random(SEED)
    selected, counts = sample(pairs, rng)
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric=load_rubric()
    groups, meta, packets = [], {}, {}
    for (fold, rep), targets in sorted(selected.items()):
        for arm in ARMS:
            row = pairs[fold,rep]["entries"][arm]
            cases = []
            texts = list(row["texts"])
            rng.shuffle(texts)
            for stratum,ref in targets:
                cid=score.digest([SEED,fold,rep,arm,ref])[:24]
                cases.append({**row["cases"][ref], "id":cid})
                meta[cid]={"fold":fold,"rep":rep,"arm":arm,"ref":ref,"stratum":stratum,
                           "first":row["grades"][ref]}
            rng.shuffle(cases)
            groups.append({"texts":texts,"question":row["question"],"cases":cases})
    rng.shuffle(groups)
    for i,group in enumerate(groups):
        label=f"{i:03d}"
        path=score.SCORE/"requests"/f"{label}.json"
        score.save(path, score.packet([group],rubric))
        packets[label]={"cases":len(group["cases"]),"sha256":score.sha(path)}
    score.save(LOCKED,{"labels":meta,"sampling":counts,"seed":SEED})
    score.save(score.SCORE/"manifest.json",{"packets":packets,"model":score.MODEL,
        "code_sha256":score.sha(Path(score.__file__)),"sample_sha256":score.sha(LOCKED),
        "reserved_questions_opened":False})
    print(json.dumps({"paired_cases":len(meta)//2,"packets":len(packets),
           "sampled":dict(Counter(r["stratum"] for r in meta.values()))}))


def summarize():
    pairs, analysis=data()
    manifest=score.load(score.SCORE/"manifest.json")
    assert score.sha(LOCKED)==manifest["sample_sha256"]
    locked=score.load(LOCKED)
    meta=locked["labels"]
    judged={}
    for label,p in sorted(manifest["packets"].items()):
        doc=score.load(score.SCORE/"responses"/f"{label}.validated.remote.json")
        assert len(doc["grades"])==p["cases"] and not judged.keys() & doc["grades"].keys()
        judged.update(doc["grades"])
    assert judged.keys()==meta.keys()
    transitions=defaultdict(Counter)
    for cid,row in meta.items():
        current=pairs[row["fold"],row["rep"]]["entries"][row["arm"]]["grades"]
        first,second=row["first"],judged[cid]
        assert current[row["ref"]]==first
        transitions[row["stratum"],row["arm"]][f"{first}->{second}"] += 1
        if (first=="F") != (second=="F") or second=="U":
            current[row["ref"]]="U"

    by_question=defaultdict(list)
    for (fold,rep),pair in sorted(pairs.items()):
        a,b=([pair["entries"][arm]["grades"]] for arm in ARMS)
        by_question[fold].append(analysis.contrast(pair["start"],pair["joint"],a,b,{"F"})["difference_pp"])
    rows=[{"fold":q,"difference_pp":[mean(x[i] for x in reps) for i in (0,1)]}
          for q,reps in sorted(by_question.items())]
    print(json.dumps({"paired_cases":len(meta)//2,"arm_decisions":len(meta),
          "preflight":score.load(score.SCORE/"measurement-preflight.json"),
          "second_judge":score.MODEL,"sampling":locked["sampling"],
          "transitions":[{"stratum":s,"arm":a,"counts":t} for (s,a),t in sorted(transitions.items())],
          "question_pp":rows,"mean_pp":[mean(r["difference_pp"][i] for r in rows) for i in (0,1)],
          "reserved_questions_opened":False}))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("operation", choices=("prepare","summarize"))
    {"prepare":prepare,"summarize":summarize}[parser.parse_args().operation]()
