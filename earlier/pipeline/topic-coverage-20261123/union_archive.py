"""Pool fixed initial and update judgments to estimate reference discovery."""
import json
from statistics import mean

import score


def main():
    p = score.SCORE / "links.remote.json"
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(p) == manifest["links_sha256"]
    rows, bank = score.load(p), {}
    for r in rows:
        label = r["packet"]
        values = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert values.keys() == set(r["case_ids"])
        bank[r["fold"], r["policy"], r["checkpoint"]] = [values[x] for x in r["case_ids"]]
    res = {}
    for name, hits in (("full", {"F"}), ("substantive", {"F", "P"})):
        res[name] = {}
        for s in ("random", "top_individual", "complementary"):
            res[name][s] = {}
            for treatment, control in (("ordinary", "private"), ("facilitated", "ordinary")):
                folds = []
                for q in range(5):
                    i, a, b = (bank[q, s, c] for c in ("initial", treatment, control))
                    extents = []
                    for x, y, z in zip(i, a, b):
                        possible = lambda k: {0, 1} if k == "U" else {int(k in hits)}
                        d = [(u or v) - (u or w) for u in possible(x)
                             for v in possible(y) for w in possible(z)]
                        extents.append((min(d), max(d)))
                    folds.append([100 * mean(v[j] for v in extents) for j in (0, 1)])
                res[name][s][f"{treatment}_minus_{control}"] = {
                    "by_question": folds, "mean": [mean(x[j] for x in folds) for j in (0, 1)]}
    score.save(score.RUN / "archive-union-aggregate.json", {"contrasts_pp": res, "questions": 5,
               "groups": len(bank), "judge": score.MODEL, "initial_grades_shared_by_conditions": True,
               "stages_scored": "initial group and updates independently",
               "unresolved": sum(x == "U" for g in bank.values() for x in g),
               "provider_api_calls": 0, "reserved_questions_opened": False})
    print(json.dumps({"complete": True, "groups": len(bank), "contrasts": 12}))


if __name__ == "__main__":
    main()
