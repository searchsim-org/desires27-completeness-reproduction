import argparse
import json
from pathlib import Path

from studies.common import models_label, read, token_count
from studies.coverage.summarize import positions
from studies.measurement.judgments import validate


def prefix(answers, ids, allowance):
    total = 0
    selected = []
    for key in ids:
        total += token_count(answers[key])
        if total > allowance:
            break
        selected.append(key)
    return selected


def summarize(example, allowance):
    answers = example["answers"]
    references = example["human_reference"]
    validate(answers, references)
    start = example["starting_answers"]
    full = positions(answers, start, "full")
    partial = positions(answers, start, "partial") - full
    unclear = positions(answers, start, "unclear") - full - partial
    absent = set(references) - full - partial - unclear
    methods = {}
    for name, periods in example["methods"].items():
        ids = periods["all"] if isinstance(periods, dict) else periods
        if name in ("original-author", "peer"):
            continue
        selected = prefix(answers, ids, allowance)
        recovered = positions(answers, selected, "full") - full - unclear
        methods[name] = {"replies": len(selected), "followup_tokens": sum(token_count(answers[key]) for key in selected),
                         "new_full": sorted(recovered),
                         "absent_to_full": sorted(recovered & absent), "partial_to_full": sorted(recovered & partial)}
    completion = {"reviewed": 0, "partial_at_nomination": 0, "author_completed": 0, "peer_completed": 0}
    for case in example.get("completion_audit", []):
        decisions = case["decisions"]
        for item in decisions.values():
            if item["label"] in ("full", "partial") and (not item["quote"] or item["quote"] not in item["answer"]):
                raise ValueError("Completion audit evidence differs from the answer")
        completion["reviewed"] += 1
        if decisions["nomination"]["label"] == "partial":
            completion["partial_at_nomination"] += 1
            completion["author_completed"] += decisions["original-author"]["label"] == "full"
            completion["peer_completed"] += decisions["peer"]["label"] == "full"
    return {"discussion": example.get("discussion_id"), "pairing": models_label(example.get("track")),
            "allowance": allowance, "human_reference_positions": len(references),
            "full_at_start": sorted(full), "methods": methods, "completion_audit": completion}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare coverage after the common start.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--allowance", type=int, default=11000)
    args = parser.parse_args()
    data = read(args.input)
    print(json.dumps([summarize(example, args.allowance) for example in data.get("examples", [data])], indent=2))
