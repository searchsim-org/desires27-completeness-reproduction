"""Aggregate observed position transitions without reading any source text."""
import json
from statistics import mean

from score import RUN, SCORE, load, sha

SELECTORS = ("complementary", "top_individual", "random")
STATES = {"F": {1}, "A": {0}, "P": {0}, "U": {0, 1}}
CELLS = {"both": (1, 1), "initial_only": (1, 0), "final_only": (0, 1), "neither": (0, 0)}


def summary(pairs):
    possible = [(STATES[a], STATES[b]) for a, b in pairs]
    stats = {}
    for name, (a, b) in CELLS.items():
        stats[name] = [mean(x == {a} and y == {b} for x, y in possible),
                       mean(a in x and b in y for x, y in possible)]
    for axis, name in enumerate(("initial_coverage", "final_coverage")):
        stats[name] = [mean(p[axis] == {1} for p in possible),
                       mean(1 in p[axis] for p in possible)]
    return stats


def main():
    aggregate = load(RUN / "membership-direct-aggregate.json")
    assert aggregate["folds"] == 5 and aggregate["repetitions"] == 2
    manifest = load(SCORE / "manifest.json")
    links_path = SCORE / "links.remote.json"
    assert sha(links_path) == manifest["links_sha256"]
    grades = {}
    for label in manifest["packets"].keys() - {"check"}:
        data = load(SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert not grades.keys() & data.keys()
        grades.update(data)
    links = load(links_path)
    assert grades.keys() == {r["case_id"] for r in links}
    grades_by_case = {(r["fold"], r["repetition"], r["selector"], r["stage"], r["reference_id"]):
                      grades[r["case_id"]] for r in links}
    results = {}
    for selector in SELECTORS:
        rows = []
        for fold in range(5):
            ids = sorted({r["reference_id"] for r in links if r["fold"] == fold})
            pairs = [(grades_by_case[fold, rep, selector, "initial", ref],
                      grades_by_case[fold, rep, selector, "direct", ref])
                     for rep in (1, 2) for ref in ids]
            rows.append(summary(pairs))
        results[selector] = {k: [100 * mean(q[k][i] for q in rows) for i in range(2)]
                             for k in rows[0]}
    with (RUN / "coverage-transitions-aggregate.json").open("x") as f:
        json.dump({"shares_pp": results, "folds": 5, "runs_per_fold": 2,
                   "metric": "full",
                   "bounds": "Unresolved grades, averaged over runs within folds then equally over folds",
                   "input_aggregate_sha256": sha(RUN / "membership-direct-aggregate.json")}, f, indent=2)
    print(json.dumps({"complete": True, "selectors": len(results)}))


if __name__ == "__main__":
    main()
