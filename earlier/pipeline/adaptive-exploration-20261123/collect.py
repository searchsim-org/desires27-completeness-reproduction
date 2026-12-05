"""Collect the five-question adaptive experiment after the judge jobs close."""
from study_prompts import prompt as _prompt
import json
from pathlib import Path
from statistics import mean

RUN = Path(__file__).resolve().parent
FOLDS = range(5)


def average(rows, outcome):
    return [mean(100 * r[outcome][i] / r["denominator"] for r in rows) for i in (0, 1)]


def main():
    rows = [json.loads((RUN / _prompt('adaptive-exploration-20261123', 'collect.15.30').format(format(fold, '02d'))).read_text()) for fold in FOLDS]
    assert {r["fold"] for r in rows} == set(FOLDS)
    assert all(not r["reserved_questions_opened"] for r in rows)
    arm_names = tuple(rows[0]["arms"])
    summary = {}
    for mode in ("full_schedule", "common_token_cap"):
        contrasts = {}
        for comparator in arm_names:
            if comparator == "adaptive_society":
                continue
            matched = [r for r in rows if comparator in r["contrasts"].get(mode, {})]
            if not matched:
                continue
            results = [r["contrasts"][mode][comparator] for r in matched]
            contrasts[comparator] = {
                "questions": [r["fold"] for r in matched],
                "difference_pp": {
                    metric: {outcome: average([r[metric] for r in results], outcome)
                             for outcome in ("new", "cumulative")}
                    for metric in results[0]
                },
            }
        summary[mode] = contrasts
    record = {
        "completed_questions": len(rows),
        "all_synthetic_controls_passed": all(all(r["controls"].values()) for r in rows),
        "per_question": rows,
        "summary": summary,
        "inference_unit": "question",
        "interval_interpretation": "unresolved judgments under one scoring instrument",
        "reserved_questions_opened": False,
    }
    destination = RUN / "adaptive-aggregate.json"
    tmp = destination.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2))
    tmp.replace(destination)
    print(json.dumps({"completed_questions": len(rows),
                      "all_synthetic_controls_passed": record["all_synthetic_controls_passed"]}))


if __name__ == "__main__":
    main()
