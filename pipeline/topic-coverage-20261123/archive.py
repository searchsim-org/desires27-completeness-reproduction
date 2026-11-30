"""Summarize the complete archived topic-coverage study on the cluster."""
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean

RUN = Path(__file__).resolve().parent
BASE = RUN.parent
SOURCE = BASE / "rq-development-closure-v1/single-case-census-v1"
SELECTORS = ("random", "top_individual", "complementary")


def load(path):
    return json.loads(path.read_text())


def avg(rows, low, high, factor=1):
    assert len(rows) == 5 and {r["fold"] for r in rows} == set(range(5))
    return [factor * mean(r[k] for r in rows) for k in (low, high)]


def main():
    assert os.environ.get("SLURM_JOB_ID")
    assert load(SOURCE / "summary.json")["complete"]
    path = SOURCE / "rq-report.json"
    data = load(path)
    assert not data["reserved_questions_opened"]
    res = {"coverage": {}, "cumulative_contrasts": {}, "new_positions": {},
           "peer_reexpression": {}, "redundancy": {}, "matched_role_family_supply": {}}
    for s in SELECTORS:
        q = [r for r in data["coverage"] if r["selector"] == s]
        res["coverage"][s] = {stage: avg([r for r in q if r["stage"] == stage],
                                         "lower", "upper", 100)
                              for stage in ("initial", "public_private", "public_ordinary", "public_facilitated", "single")}
        res["cumulative_contrasts"][s] = {
            row["comparison"]: [row["mean_lower_pp"], row["mean_upper_pp"]]
            for row in data["comparisons"] if row["selector"] == s
            and row["comparison"].startswith("public_")}
        assert len(res["cumulative_contrasts"][s]) == 3
        pairs = [r for r in data["flows"] if r["selector"] == s]
        for r in pairs:
            r["lo_pct"] = 100 * r["update_new_lower"] / r["reference_count"]
            r["hi_pct"] = 100 * r["update_new_upper"] / r["reference_count"]
        res["new_positions"][s] = {c: avg([r for r in pairs if r["condition"] == c],
                                          "lo_pct", "hi_pct")
                                   for c in ("private", "ordinary", "facilitated")}
        e = [r for r in data["peer_reexpression"] if r["selector"] == s]
        res["peer_reexpression"][s] = {
            c: avg([r for r in e if r["comparison"] == c],
                   "excess_peer_initial_reexpression_lower_pp", "excess_peer_initial_reexpression_upper_pp")
            for c in ("facilitated_minus_ordinary", "facilitated_minus_private", "ordinary_minus_private")}
        res["redundancy"][s] = {
            c: avg([r for r in data["reference_pair_redundancy"] if r["selector"] == s and r["condition"] == c],
                   "reference_pair_overlap_lower", "reference_pair_overlap_upper", 100)
            for c in ("private", "ordinary", "facilitated")}
    for population in sorted({r["population"] for r in data["matched_role_family_supply"]}):
        res["matched_role_family_supply"][population] = avg(
            [r for r in data["matched_role_family_supply"] if r["population"] == population], "lower", "upper", 100)
    with (RUN / "archive-topic-coverage.json").open("x") as f:
        json.dump({**res, "source_sha256": sha256(path.read_bytes()).hexdigest(),
                   "questions": 5, "metric": "full-position perspective recall",
                   "notes": ["Historical completed source census; one reference frame and one original replay.",
                             "Private and peer updates share initial answers; their public unions include both.",
                             "The original single-call allowance and society expenditure differ.",
                             "Bounds express unresolved grades under the archival rubric."],
                   "reserved_questions_opened": False}, f, indent=2)
    print(json.dumps({"complete": True, "scope": "all three archived rosters and public interaction contrasts"}))


if __name__ == "__main__":
    main()
