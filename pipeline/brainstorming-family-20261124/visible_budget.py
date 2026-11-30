"""Evaluate the signed-in generation bank at fixed visible-word checkpoints."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean
import sys

import score

TOP = score.RUN.parent
GENERATION = TOP / "generations"
ARMS = {"single": 1, "independent": 10, "sequential": 10}
CHECKPOINTS = (300, 600)


def prefix(records, maximum):
    texts, used = [], 0
    for record in records:
        words = record["text"].split()
        chunk = words[:maximum-used]
        if chunk:
            # Retain original whitespace for exact witness checking.
            import re
            spans = list(re.finditer(r"\S+", record["text"]))
            texts.append(record["text"][:spans[len(chunk)-1].end()])
            used += len(chunk)
        if used == maximum:
            break
    return texts, used


def prepare(prefix_ready=False):
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    plan = score.load(TOP / "generation-plan.remote.json")
    assert not plan["reserved_questions_opened"]
    frame, maps = score.load(score.FRAME), score.load(score.MAPS)
    rows, eligibility = [], []
    for cell in plan["cells"]:
        fold = cell["fold"]
        refs = [r for r in frame["references"] if r["issue"] == cell["issue"]]
        assert refs
        bank = {}
        for arm, size in ARMS.items():
            records = []
            for i in range(size):
                path = GENERATION / f"{fold}-{arm}-{i}.json"
                if prefix_ready and not path.exists():
                    break
                records.append(score.load(path))
            bank[arm] = records
        usages = {}
        for arm, records in bank.items():
            u = [r["provider_usage"] for r in records]
            usages[arm] = {k: sum(r[k] for r in u) if all(k in r for r in u) else None
                           for k in ("input_tokens", "output_tokens", "cached_input_tokens")}
            assert all(r["model"] == plan["model"] for r in records)
        for cap in CHECKPOINTS:
            prefixes = {arm: prefix(records, cap) for arm, records in bank.items()}
            eligible = all(n == cap for _, n in prefixes.values())
            if prefix_ready:
                assert eligible, (fold, cap)
            eligibility.append(dict(fold=fold, words=cap, eligible=eligible,
                                    realized_words={arm: n for arm, (_, n) in prefixes.items()},
                                    expenditure=usages, full_records_available={
                                        arm: len(bank[arm]) == size for arm, size in ARMS.items()}))
            if not eligible:
                continue
            for arm, (texts, _) in prefixes.items():
                cases = []
                for r in refs:
                    record = maps[r["id"]]
                    assert record["valid"] and not record["unresolved"]
                    cases.append({"id": score.digest([fold, cap, arm, r["id"]])[:24],
                                  "reference": r["reference"], "requirements": {
                                      str(i): v["t"] for i,v in enumerate(record["map"]["required"])}})
                rows.append((fold, cap, arm, texts, cases, cell["question"]))
    import random
    random.Random(2026112402).shuffle(rows)
    packets = dict(score.load(score.SCORE / "preflight-manifest.json")["packets"])
    for i, (fold, cap, arm, texts, cases, question) in enumerate(rows):
        label = f"{i:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        packet = score.packet([{"texts": texts, "cases": cases, "question": question}], rubric)
        if path.exists():
            assert score.load(path) == packet
        else:
            score.save(path, packet)
        packets[label] = {"sha256": score.sha(path), "fold": fold, "words": cap, "arm": arm,
                          "ids": [c["id"] for c in cases]}
    score.save(score.SCORE / "manifest.json", {"packets": packets, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "reserved_questions_opened": False})
    score.save(score.RUN / "eligibility-and-expenditure.json", eligibility)
    print(json.dumps({"packets": len(rows), "prefix_ready": prefix_ready}))


def aggregate(shared_only=False):
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    cells = {}
    for label, row in manifest["packets"].items():
        if label == "check":
            continue
        grades = score.load(score.SCORE / "responses" / f"{label}.validated.remote.json")["grades"]
        assert grades.keys() == set(row["ids"])
        n = len(grades)
        count = Counter(grades.values())
        cells[row["fold"], row["words"], row["arm"]] = {
            "full": [100*count["F"]/n, 100*(count["F"]+count["U"])/n],
            "full_or_partial": [100*(count["F"]+count["P"])/n, 100*(n-count["A"])/n],
        }
    same_questions = {0, 1}
    reports = {}
    for cap in (300,) if shared_only else CHECKPOINTS:
        folds = sorted({fold for fold, words, _ in cells if words == cap})
        if shared_only:
            folds = [f for f in folds if f in same_questions]
        rows = {}
        for arm in ("single", "sequential"):
            a = [[cells[q, cap, "independent"], cells[q, cap, arm]] for q in folds]
            rows[arm] = {k: [mean(p[0][k][0]-p[1][k][1] for p in a),
                             mean(p[0][k][1]-p[1][k][0] for p in a)] for k in
                         ("full", "full_or_partial")} if a else None
        reports[cap] = {"eligible_folds": folds, "independent_minus_control_pp": rows}
    name = "shared-questions-aggregate.json" if shared_only else "gpt-brainstorming-aggregate.json"
    score.save(score.RUN / name, {
        "contrasts": reports, "generation_model": score.load(TOP / "generation-plan.remote.json")["model"],
        "judge": score.MODEL, "eligibility_and_expenditure": score.load(score.RUN / "eligibility-and-expenditure.json"),
        "reserved_questions_opened": False})
    print(json.dumps({"checkpoints": len(reports)}))


if __name__ == "__main__":
    {"prepare": prepare, "prepare-ready": lambda: prepare(prefix_ready=True),
     "aggregate": aggregate, "shared": lambda: aggregate(shared_only=True)}[sys.argv[1]]()
