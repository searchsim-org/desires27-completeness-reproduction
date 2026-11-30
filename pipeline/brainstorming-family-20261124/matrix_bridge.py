"""Regrade the prior Qwen/Mistral outputs at the shared 300-word checkpoint."""
from study_prompts import prompt as _prompt
from collections import defaultdict, Counter
from pathlib import Path
from statistics import mean
import json
import random
import sqlite3
import sys

import score
from visible_budget import prefix

MATRIX = score.BASE / "topic-coverage-20261123-v1"
ARCHIVE = score.BASE / "brainstorming-family-20261124-v1"
POLICIES = {"standpoint": "independent", "single_call": "single", "single_sequence": "sequential"}


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    folds = set(score.load(ARCHIVE / "frontier-brainstorming-aggregate.json")["question_folds"])
    assert len(folds) == 2
    bank = defaultdict(list)
    for p in sorted(MATRIX.glob("generation-*.sqlite")):
        with sqlite3.connect(p.as_uri()+"?mode=ro", uri=True) as db:
            for payload, in db.execute('select payload from events'):
                r = json.loads(payload)
                if r["fold"] in folds and r["policy"] in POLICIES and r["sequence"] < 10:
                    bank[r["fold"], r["family"], r["rep"], POLICIES[r["policy"]]].append(r)
    assert len(bank) == 24
    frames, maps = score.load(score.FRAME), score.load(score.MAPS)
    keys = sorted(bank)
    random.Random(20261124).shuffle(keys)
    packets = dict(score.load(score.SCORE/"preflight-manifest.json")["packets"])
    for i, key in enumerate(keys):
        fold, model, rep, arm = key
        answers = sorted(bank[key], key=lambda r: r["sequence"])
        texts, n = prefix(answers, 300)
        if n != 300:
            continue
        refs = [r for r in frames["references"] if r["issue"] == answers[0]["issue"]]
        cases = []
        for r in refs:
            m = maps[r["id"]]
            assert m["valid"] and not m["unresolved"]
            cases.append({"id": score.digest([key, r["id"]])[:24], "reference": r["reference"],
                          "requirements": {str(k): c["t"] for k,c in enumerate(m["map"]["required"])}})
        label = f"{i:03d}"
        path = score.SCORE/"requests"/(label+".json")
        score.save(path, score.packet([{"texts":texts, "cases":cases, "question":refs[0]["question"]}], rubric))
        packets[label] = {"sha256":score.sha(path),"key":list(key),"ids":[r["id"] for r in cases]}
    score.save(score.SCORE/"manifest.json", {"packets":packets,"model":score.MODEL,
               "code_sha256":score.sha(Path(score.__file__)),"reserved_questions_opened":False})
    print(json.dumps({"packets":len(packets)-1, "words":300,"folds":sorted(folds)}))


def aggregate():
    assert score.load(score.SCORE/"measurement-preflight.json")["passed"]
    grades = {}
    for label, p in score.load(score.SCORE/"manifest.json")["packets"].items():
        if label == "check":
            continue
        d = score.load(score.SCORE/"responses"/(label+".validated.remote.json"))["grades"]
        assert d.keys() == set(p["ids"])
        grades[tuple(p["key"])] = Counter(d.values())
    results = {}
    for model in ("qwen","mistral"):
        for arm in ("single", "sequential"):
            matched = defaultdict(list)
            for (fold, name, rep, kind), base in grades.items():
                if name != model or kind != "independent" or (fold,name,rep,arm) not in grades:
                    continue
                cand = grades[fold,name,rep,arm]
                n = base.total()
                assert n == cand.total()
                matched[fold].append([100*(base["F"]-cand["F"]-cand["U"])/n,
                    100*(base["F"]+base["U"]-cand["F"])/n])
            results[f"{model}:{arm}"] = {"folds": sorted(matched),
                "full_advantage_pp":[mean(mean(r[j] for r in a) for a in matched.values()) for j in (0,1)]
                if matched else None}
    score.save(score.RUN/"matrix-matched-300-aggregate.json",{
        "contrasts":results,"records":len(grades),"words":300,"reserved_questions_opened":False})
    print(json.dumps({"contrasts":len(results),"records":len(grades)}))


if __name__=="__main__":
    {"prepare": prepare, "aggregate":aggregate}[sys.argv[1]]()
