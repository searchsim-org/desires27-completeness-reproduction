"""Evaluate the frozen literal rosters on the original complete initial-answer census."""
import json
import os
from pathlib import Path
import sys

from analyze_archive import (BASE, CENSUS, SELECTORS, file_hash, load, source_key,
                             summarize)

RUN = Path(__file__).resolve().parent


def main():
    assert os.environ.get("SLURM_JOB_ID")
    sys.path.insert(0, str(BASE / "rq-closure-code-v1"))
    from core import bounds

    roster_path = RUN / "literal-rosters.remote.json"
    plan_path = CENSUS / "plan.remote.json"
    assert file_hash(plan_path) == load(RUN / "analysis-freeze.json")["census_plan_sha256"]
    rosters, plan = load(roster_path), load(plan_path)
    assert {(r["fold"], r["selector"]) for r in rosters} == {
        (fold, selector) for fold in range(5) for selector in SELECTORS}
    assert sum(len(row["references"]) for row in plan["references"].values()) == 279
    inputs = {"roster_sha256": file_hash(roster_path), "census_plan_sha256": file_hash(plan_path),
              "repetitions": 1, "questions": 5, "held_out_from_selector_training": True,
              "stage": "initial", "generation_bank": "original", "metric": "binary full-position expression",
              "new_generations": 0, "paid_API_calls": 0, "reserved_questions_opened": False,
              "raw_processing_remote": True, "slurm_job_id": os.environ["SLURM_JOB_ID"]}
    with (RUN / "literal-initial-archive-freeze.json").open("x") as f:
        json.dump(inputs, f, indent=2)

    banks, groups, frames = {}, {}, {}
    for row in rosters:
        issue, fold = row["issue"], row["fold"]
        assert issue not in row["selection_training_issues"]
        frame = {r["id"] for r in plan["references"][issue]["references"]}
        assert fold not in frames or frame == frames[fold]
        frames[fold] = frame
        selected = [plan["sources"][source_key("initial", issue, candidate=c)]["task_id"]
                    for c in row["candidate_ids"]]
        assert len(selected) == len(set(selected)) == 10
        groups[fold, row["selector"]] = selected
        for task in set(selected) - banks.keys():
            values = load(CENSUS / "decisions" / (task + ".json"))["values"]
            assert set(values) <= frame
            banks[task] = ({r for r in frame if values.get(r) is True},
                           {r for r in frame if values.get(r) is not False})

    contrasts = []
    for comparator in SELECTORS[1:]:
        rows = []
        for fold, frame in sorted(frames.items()):
            groups_to_compare = [groups[fold, "complementary"], groups[fold, comparator]]
            low, high = bounds(banks, groups_to_compare, frame, lambda a, b: a - b)
            rows.append({"fold": fold, "references": len(frame),
                         "lower_pp": 100 * low / len(frame), "upper_pp": 100 * high / len(frame)})
        contrasts.append({"comparator": comparator, **summarize(rows)})
    with (RUN / "literal-initial-archive-aggregate.json").open("x") as f:
        json.dump({"freeze": inputs, "contrasts": contrasts,
                   "qualification": "Single archived run with existing labels. "
                   "Distinct from both frozen corrected-bank realizations."}, f, indent=2)
    print(json.dumps({"complete": True, "contrasts": len(contrasts)}))


if __name__ == "__main__":
    main()
