"""Report the observed objective on the calibration topics used to select each roster."""
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import mean

from analyze_archive import INTERVIEWS, SELECTORS, load

RUN = Path(__file__).resolve().parent


def main():
    assert os.environ.get("SLURM_JOB_ID")
    rosters = load(RUN / "literal-rosters.remote.json")
    positions = {}
    for row in load(INTERVIEWS / "packets.remote.json"):
        issue = row["private"]["issue"]
        candidate = row["private"]["candidate_id"]
        file = INTERVIEWS / "deepseek-flash" / (row["packet_id"] + ".json")
        data = load(file) if file.exists() else {}
        positions[candidate, issue] = {(issue, r["id"]) for r in data.get("decisions", [])
                                       if data.get("state") in {"complete", "partial"}
                                       and r["full"] is True and not r["unresolved"]}
    assert len(positions) == 160
    rows = defaultdict(dict)
    for r in rosters:
        training = r["selection_training_issues"]
        assert len(set(training)) == 4 and r["issue"] not in training
        covered = set().union(*(positions[c, q] for c in r["candidate_ids"] for q in training))
        rows[r["fold"]][r["selector"]] = len(covered)
    assert len(rows) == 5 and all(set(r) == set(SELECTORS) for r in rows.values())
    aggregate = {"by_fold": [{"fold": n, **s} for n, s in sorted(rows.items())],
                 "mean_known_covered_positions": {s: mean(r[s] for r in rows.values()) for s in SELECTORS},
                 "interpretation": "Descriptive fit to the selection labels. Calibration topics overlap "
                                   "across folds. Unknown matches earn no selection credit.",
                 "generation_job_id": os.environ["SLURM_JOB_ID"], "paid_API_calls": 0}
    with (RUN / "calibration-fit-aggregate.json").open("x") as f:
        json.dump(aggregate, f, indent=2)
    print(json.dumps({"complete": True, "folds": len(rows)}))


if __name__ == "__main__":
    main()
