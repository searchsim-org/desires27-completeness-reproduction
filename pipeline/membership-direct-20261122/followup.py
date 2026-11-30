"""Run-level coverage ledger and preregistered balanced-random sensitivity."""
from study_prompts import prompt as _prompt
import json
import os
from pathlib import Path
import random
import sqlite3
from statistics import mean
import sys

import score

PARENT = score.BASE / "membership-direct-20261122-v1"
RUN = score.RUN
DRAWS = ("random_1", "random_2", "random_3")
BASELINES = ("complementary", "top_individual", "random")


def saved_rows(root):
    manifest = score.load(root / "scoring/manifest.json")
    links = root / "scoring/links.remote.json"
    assert score.sha(links) == manifest["links_sha256"]
    grades = {}
    for label in manifest["packets"].keys() - {"check"}:
        saved = score.load(root / f"scoring/responses/{label}.validated.remote.json")
        assert not grades.keys() & saved["grades"].keys()
        grades.update(saved["grades"])
    rows = {(r["fold"], r["repetition"], r["selector"], r["stage"], r["reference_id"]):
            grades[r["case_id"]] for r in score.load(links)}
    return rows


def transitions():
    from coverage_transitions import summary

    rows = saved_rows(PARENT)
    assert len(rows) == 3348
    results = {}
    for rep in (1, 2):
        group = {}
        for selector in BASELINES:
            folds = []
            for q in range(5):
                pairs = [(v, rows[q, rep, selector, "direct", ref])
                         for (fold, r, s, stage, ref), v in rows.items()
                         if (fold, r, s, stage) == (q, rep, selector, "initial")]
                folds.append(summary(pairs))
            group[selector] = {k: [100 * mean(f[k][i] for f in folds) for i in range(2)]
                               for k in folds[0]}
        results[rep] = group
    score.save(RUN / "transitions-by-run-aggregate.json",
               {"runs": results, "question_weighting": "equal", "metric": "full-position recall",
                "prior_grade_manifest": score.sha(PARENT / "scoring/manifest.json")})
    print(json.dumps({"transition_runs": len(results)}))


def freeze_draws():
    previous = score.load(PARENT / "literal-rosters.remote.json")
    sys.path.insert(0, str(score.BASE / "parallel-rq-code-v1/explicit-protocol-code-v1"))
    from confirm_explicit_prepare import checked_plan, initial_bank

    bank = initial_bank(checked_plan())
    rng = random.Random(2026112301)
    retained = []
    for fold in range(5):
        original = [r for r in previous if r["fold"] == fold]
        template, = [r for r in original if r["selector"] == "random"]
        q = template["issue"]
        excluded = {tuple(r["candidate_ids"]) for r in original}
        candidates = sorted(c for issue, rep, c in bank if issue == q and rep == 1)
        families = [[c for c in candidates if c.startswith(f + ":")] for f in ("qwen", "mistral")]
        assert [len(group) for group in families] == [16, 16]
        for draw in DRAWS:
            roster = tuple(sorted(sum((rng.sample(family, 5) for family in families), [])))
            while roster in excluded:
                roster = tuple(sorted(sum((rng.sample(family, 5) for family in families), [])))
            excluded.add(roster)
            retained.append({**template, "candidate_ids": roster, "selector": draw})
    assert len(retained) == 15
    score.save(RUN / "literal-rosters.remote.json", retained)
    score.save(RUN / "followup-freeze.json",
               {"seed": 2026112301, "draw_labels": DRAWS, "draws_per_question": 3,
                "final_answers": 30, "repetitions": [1, 2], "folds": 5,
                "finalizer_and_criterion": "same pinned model, prompts, seeds and rubric as original comparison",
                "primary": "full-position final-answer recall",
                "output": "all three draw aggregates, question ranges, and comparison to fixed baselines",
                "parent_roster_sha256": score.sha(PARENT / "literal-rosters.remote.json"),
                "code_sha256": score.sha(Path(__file__)), "reserved_questions_opened": False})
    print(json.dumps({"rosters_frozen": len(retained)}))


def generate():
    import synthesize

    synthesize.RUN = RUN
    synthesize.SELECTORS = set(DRAWS)
    synthesize.main()


def prepare():
    from audit_hosted_packets import load_rubric

    receipt = score.load(RUN / "synthesis-receipt.json")
    dbpath = RUN / "direct-endpoints.remote.sqlite"
    assert receipt["complete"] and score.sha(dbpath) == receipt["database_sha256"]
    with sqlite3.connect("file:" + str(dbpath) + "?mode=ro", uri=True) as conn:
        ends = [json.loads(payload) for (payload,) in conn.execute('select payload from endpoints order by key')]
    assert len(ends) == 30
    rubric = load_rubric()
    assert score.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    frame, maps = score.load(score.FRAME), score.load(score.MAPS)
    rng = random.Random(2026112302)
    rng.shuffle(ends)
    _, preflight = score.get_packet("check")
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    packets = dict(preflight["packets"])
    links = []
    for index, e in enumerate(ends):
        refs = [r for r in frame["references"] if r["issue"] == e["issue"]]
        assert len(refs) in (45, 47, 57, 62, 68) and e["selector"] in DRAWS
        cases = []
        for r in refs:
            m = maps[r["id"]]
            assert m["valid"] and not m["unresolved"]
            cid = score.digest(["additional-random", e["source_id"], r["id"]])[:24]
            cases.append({"id": cid, "reference": r["reference"],
                          "requirements": {str(i): v["t"] for i, v in enumerate(m["map"]["required"])}})
            links.append({"case_id": cid, "fold": e["fold"], "repetition": e["repetition"],
                          "selector": e["selector"], "stage": "direct", "reference_id": r["reference_id"]})
        label = f"{index:03d}"
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([{"texts": [e["text"]], "cases": cases,
                                        "question": refs[0]["question"]}], rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(cases)}
    assert len(links) == 1674 and len({r["case_id"] for r in links}) == 1674
    linked = score.SCORE / "links.remote.json"
    score.save(linked, links)
    score.save(score.SCORE / "manifest.json",
               {"packets": packets, "model": score.MODEL, "code_sha256": score.sha(Path(score.__file__)),
                "links_sha256": score.sha(linked), "criterion_sha256": score.CRITERION_SHA})
    print(json.dumps({"natural_packets": len(ends), "natural_cases": len(links)}))


def aggregate():
    original, new = saved_rows(PARENT), saved_rows(RUN)
    assert len(new) == 1674
    rows = {**original, **new}
    results = {}
    for s in BASELINES + DRAWS:
        by_fold = []
        for q in range(5):
            values = [v for (fold, rep, selector, stage, ref), v in rows.items()
                      if (fold, selector, stage) == (q, s, "direct")]
            assert len(values) in (90, 94, 114, 124, 136)
            by_fold.append([100 * values.count("F") / len(values),
                            100 * (values.count("F") + values.count("U")) / len(values)])
        results[s] = {"by_question": by_fold, "mean": [mean(f[i] for f in by_fold) for i in (0, 1)]}
    score.save(RUN / "balanced-random-aggregate.json",
               {"full_recall_pct": results, "judge": score.MODEL, "folds": 5, "runs_per_question": 2,
                "new_random_draws_per_question": 3, "original_random_draw_retained": True,
                "unresolved_new": sum(v == "U" for v in new.values()), "paid_provider_calls": 0})
    print(json.dumps({"random_sensitivity_complete": True}))


if __name__ == "__main__":
    op, = sys.argv[1:]
    assert op in {"transitions", "freeze_draws", "generate", "prepare", "aggregate"}
    if op in {"transitions", "freeze_draws", "generate", "prepare"}:
        assert os.environ.get("SLURM_JOB_ID")
    sys.path.insert(0, str(score.CODE))
    globals()[op]()
