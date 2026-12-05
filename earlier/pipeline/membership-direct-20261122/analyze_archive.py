"""Compare three frozen rosters using existing direct-synthesis responses."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean
import sys

BASE = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
CENSUS = BASE / "rq-development-closure-v1/single-case-census-v1"
DIRECT = BASE / "parallel-rq-closure-v1/direct-synthesis-v1"
INTERVIEWS = BASE / "interview-measurement-v1/recovered-v1"
SELECTORS = ("complementary", "top_individual", "random")
STAGES = ("initial", "direct")


def load(path):
    return json.loads(path.read_text())


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def source_key(stage, issue, candidate=None, selector=None, condition=None):
    return digest(dict(stage=stage, issue=issue, candidate=candidate,
                       selector=selector, condition=condition))


def summarize(rows):
    return {"lower_pp": mean(row["lower_pp"] for row in rows),
            "upper_pp": mean(row["upper_pp"] for row in rows),
            "positive_questions": sum(row["lower_pp"] > 0 for row in rows),
            "negative_questions": sum(row["upper_pp"] < 0 for row in rows),
            "leave_one_question_out": [
                {"excluded_fold": row["fold"],
                 "lower_pp": mean(x["lower_pp"] for x in rows if x != row),
                 "upper_pp": mean(x["upper_pp"] for x in rows if x != row)}
                for row in rows],
            "folds": rows}


def stage_records(cells, groups, banks, refs, bounds):
    records = []
    for stage in STAGES:
        for baseline in SELECTORS[1:]:
            rows = []
            for fold in range(5):
                frame = refs[cells[fold, baseline]["issue"]]
                comp = groups[fold, "complementary", stage]
                other = groups[fold, baseline, stage]
                low, high = bounds(banks, [comp, other], frame, lambda a, b: a - b)
                rows.append({"fold": fold, "references": len(frame),
                             "lower_pp": 100 * low / len(frame),
                             "upper_pp": 100 * high / len(frame)})
            records.append(dict(stage=stage, comparator=baseline, **summarize(rows)))
    return records


def ordinal_difference(values, a, b, metric):
    if a == b:
        return 0, 0
    hits = {"F"} if metric == "full" else {"F", "P"}
    candidates = lambda t: {0, 1} if values[t]["grade"] == "U" else {int(values[t]["grade"] in hits)}
    left, right = candidates(a), candidates(b)
    return min(left) - max(right), max(left) - min(right)


def calibration_alignment(cells):
    """Reconstruct the article's unit-union version using archived calibration labels."""
    packets = load(INTERVIEWS / "packets.remote.json")
    original = load(INTERVIEWS / "ranking-aggregate.json")
    legacy = {(r["fold"], r["selector"]): tuple(sorted(r["candidate_ids"]))
              for r in original["rosters"]
              if r["channel"] == "deepseek-flash" and r["scenario"] == "known_full"}
    issues = sorted({r["private"]["issue"] for r in packets})
    pool = sorted({r["private"]["candidate_id"] for r in packets})
    assert len(issues) == 5 and len(pool) == 32 and len(packets) == 160
    assert set(Counter((r["private"]["issue"], r["private"]["candidate_id"])
                       for r in packets).values()) == {1}
    coverage = {}
    for packet in packets:
        candidate = packet["private"]["candidate_id"]
        issue = packet["private"]["issue"]
        file = INTERVIEWS / "deepseek-flash" / (packet["packet_id"] + ".json")
        decisions = load(file) if file.exists() else {}
        coverage[candidate, issue] = {
            (issue, row["id"]) for row in decisions.get("decisions", [])
            if (decisions.get("state") in ("complete", "partial")
                and row["full"] is True and not row["unresolved"])
        }
    audit, rosters = [], []
    for fold, issue in enumerate(issues):
        for policy in SELECTORS[:2]:
            cell = cells[fold, policy]
            assert issue == cell["issue"] and legacy[fold, policy] == tuple(cell["candidate_ids"])
            training = [q for q in issues if q != issue]
            assert training == sorted(cell["selection_training_issues"])
            fits = {c: set().union(*(coverage[c, q] for q in training)) for c in pool}
            chosen, covered, mix = [], set(), Counter()
            for _ in range(10):
                eligible = [c for c in pool if c not in chosen and mix[c.split(":")[0]] < 5]
                winner = min(eligible, key=lambda c: (-len(fits[c] - covered if policy ==
                                                          "complementary" else fits[c]), c))
                chosen.append(winner)
                mix[winner.split(":")[0]] += 1
                covered |= fits[winner]
            assert all(v == 5 for v in mix.values())
            audit.append({"fold": fold, "selector": policy,
                          "members_shared_with_archived_roster": len(set(chosen) & set(cell["candidate_ids"]))})
            rosters.append(dict(cell, candidate_ids=sorted(chosen)))
        rosters.append(cells[fold, "random"])
    return audit, rosters


def main():
    assert os.environ.get("SLURM_JOB_ID"), "Process archives on the remote cluster"
    sys.path.insert(0, str(BASE / "rq-closure-code-v1"))
    from core import bounds

    freeze = load(DIRECT / "freeze.json")
    for name, expected in freeze["parent_sha256"].items():
        assert file_hash(Path(name)) == expected
    assert load(CENSUS / "summary.json")["complete"]
    plan = load(CENSUS / "plan.remote.json")
    cells = {(r["fold"], r["selector"]): r for r in plan["generation"]["cells"]}
    assert set(cells) == {(fold, selector) for fold in range(5) for selector in SELECTORS}
    refs = {q: {r["id"] for r in v["references"]} for q, v in plan["references"].items()}
    assert sum(map(len, refs.values())) == 279

    # Freeze what is being compared before opening any evaluation outcomes.
    run = Path(__file__).resolve().parent
    receipt = {"protocol": "membership-direct-archive-v1",
               "selectors": list(SELECTORS), "stages": list(STAGES),
               "question_weighting": "Equal across five development questions",
               "primary_metric": "binary full-position expression",
               "endpoint_sensitivity": ["graded full", "graded full or partial"],
               "calibration_alignment": "unit union with question identities and lexical ties",
               "raw_processing_remote": True, "new_generations": 0, "paid_API_calls": 0,
               "reserved_questions_opened": False,
               "code_sha256": file_hash(Path(__file__)),
               "census_plan_sha256": file_hash(CENSUS / "plan.remote.json"),
               "direct_freeze_sha256": file_hash(DIRECT / "freeze.json")}
    with (run / "analysis-freeze.json").open("x") as stream:
        json.dump(receipt, stream, indent=2)

    alignment, literal_rosters = calibration_alignment(cells)
    with (run / "literal-rosters.remote.json").open("x") as stream:
        json.dump(literal_rosters, stream, indent=2)
    groups, banks = {}, {}
    for (fold, selector), cell in cells.items():
        q, members = cell["issue"], cell["candidate_ids"]
        assert len(members) == len(set(members)) == 10
        assert Counter(c.split(":")[0] for c in members) == {"qwen": 5, "mistral": 5}
        initial = [source_key("initial", q, candidate=c) for c in members]
        final = source_key("final", q, selector=selector, condition="direct")
        for stage, keys in zip(STAGES, (initial, [final])):
            ids = [plan["sources"][k]["task_id"] for k in keys]
            groups[fold, selector, stage] = ids
            for task in set(ids) - banks.keys():
                v = load(CENSUS / "decisions" / (task + ".json"))["values"]
                assert set(v) <= refs[q]
                banks[task] = ({r for r in refs[q] if v.get(r) is True},
                               {r for r in refs[q] if v.get(r) is not False})
    primary = stage_records(cells, groups, banks, refs, bounds)

    endpoint_plan = load(DIRECT / "plan.remote.json")
    assert digest(endpoint_plan) == freeze["plan_sha256"]
    endpoint = {(r["fold"], r["selector"], r["reference_id"]): r["id"]
                for r in endpoint_plan["tasks"]}
    assert len(endpoint) == 837
    for row in endpoint_plan["tasks"]:
        assert row["condition"] == "direct"
        assert [row["source_id"]] == groups[row["fold"], row["selector"], "direct"]
    grades = load(DIRECT / "measurement.remote.json")
    assert set(endpoint.values()) <= grades.keys()
    assert all(grades[t]["grade"] in {"A", "P", "U", "F"} for t in endpoint.values())
    sensitivity = []
    for metric in ("full", "substantive"):
        for baseline in SELECTORS[1:]:
            rows = []
            for fold in range(5):
                frame = refs[cells[fold, baseline]["issue"]]
                values = [ordinal_difference(grades, endpoint[fold, "complementary", r],
                                             endpoint[fold, baseline, r], metric) for r in frame]
                lo, hi = map(mean, zip(*values))
                rows.append({"fold": fold, "references": len(frame),
                             "lower_pp": 100 * lo, "upper_pp": 100 * hi})
            sensitivity.append(dict(metric=metric, comparator=baseline, **summarize(rows)))
    outcome = {"freeze": receipt, "comparison": "archived complementary minus comparator",
               "binary_census": primary, "graded_direct_sensitivity": sensitivity,
               "calibration_rule_alignment": alignment,
               "scope": "Archived development rosters, same direct synthesis, one original run. "
                        "Sensitivity uses a different instrument on identical direct outputs. "
                        "Neither instrument provides a human accuracy estimate."}
    with (run / "archive-aggregate.json").open("x") as stream:
        json.dump(outcome, stream, indent=2)
    print(json.dumps({"status": "complete", "contrasts": len(primary) + len(sensitivity),
                      "initial_sources": len({s for g in groups.values() for s in g}) - 15}))


if __name__ == "__main__":
    main()
