"""Check ordinal archive contrasts and subset consistency without opening source text."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

import score

RUN, SCORE = score.RUN, score.SCORE
COMPARISONS = (("ordinary", "private"), ("facilitated", "ordinary"))
ROSTERS = ("random", "top_individual", "complementary")


def difference(a, b, hits):
    left = [v in hits for v in a]
    right = [v in hits for v in b]
    return [100 * (sum(left) - sum(right) - b.count("U")) / len(a),
            100 * (sum(left) + a.count("U") - sum(right)) / len(a)]


def main():
    mf = score.load(SCORE / "manifest.json")
    assert score.sha(SCORE / "links.remote.json") == mf["links_sha256"]
    data = {}
    for r in score.load(SCORE / "links.remote.json"):
        evidence = score.load(SCORE / "responses" / (r["packet"] + ".validated.remote.json"))
        grades = evidence["grades"]
        assert grades.keys() == set(r["case_ids"])
        data[r["fold"], r["policy"], r["checkpoint"]] = [grades[c] for c in r["case_ids"]]
    assert len(data) == 60
    res, nested = {}, defaultdict(dict)
    for label, hits in (("full", {"F"}), ("substantive", {"F", "P"})):
        res[label] = {}
        for roster in ROSTERS:
            res[label][roster] = {}
            for a, b in COMPARISONS:
                arrays = [(data[q, roster, a], data[q, roster, b]) for q in range(5)]
                rows = [difference(a, b, hits) for a, b in arrays]
                res[label][roster][a + "_minus_" + b] = [mean(x[i] for x in rows) for i in (0, 1)]
            for condition in ("private", "ordinary", "facilitated"):
                pairs = [(a, b) for q in range(5) for a, b in
                         zip(data[q, roster, "initial"], data[q, roster, condition])]
                nested[label][f"{roster}:{condition}"] = {
                    "initial_positive": sum(i in hits for i, _ in pairs),
                    "lost_in_superset_certain": sum(i in hits and u not in hits | {"U"} for i, u in pairs),
                    "possible_unresolved_loss": sum(i in hits and u == "U" for i, u in pairs)}
    score.save(RUN / "ordinal-archive-checks.json",
               {"contrasts_pp": res, "subset_checks": nested, "questions": 5,
                "rule": "Independently judged initial pools must be subsets of their cumulative pools",
                "bounds": "Unresolved decisions, before any cross-instrument correction",
                "manifest_sha256": score.sha(SCORE / "manifest.json")})
    print(json.dumps({"checked": 60, "contrasts": 12}))


if __name__ == "__main__":
    main()
