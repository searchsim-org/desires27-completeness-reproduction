import argparse
from pathlib import Path

from studies.common import read, write

LABELS = ("full", "partial", "unclear", "absent")


def validate(answers, references):
    for key, answer in answers.items():
        votes = answer["judgments"]
        if set(votes) != set(references):
            raise ValueError(f"Reference IDs differ for {key}")
        for vote in votes.values():
            label, quote = vote["label"], vote.get("quote")
            if label not in LABELS:
                raise ValueError(f"Invalid grade for {key}")
            if label in ("full", "partial") and (not quote or quote not in answer["text"]):
                raise ValueError(f"Invalid evidence for {key}")


def packets(trace, references):
    return {key: {"question": trace["question"], "references": references,
                  "answers": {"A": answer["text"]}} for key, answer in trace["answers"].items()}


def attach(trace, references, decisions):
    if set(trace["answers"]) != set(decisions):
        raise ValueError("The decisions must cover every answer")
    answers = {}
    for key, answer in trace["answers"].items():
        votes = decisions[key]
        if len({v["id"] for v in votes}) != len(votes):
            raise ValueError(f"Duplicate reference IDs for {key}")
        answers[key] = {**answer, "judgments": {v["id"]: {"label": v["label"], "quote": v.get("quote")}
                                              for v in votes}}
    validate(answers, references)
    return {**trace, "human_reference": references, "answers": answers}


def main():
    parser = argparse.ArgumentParser(description="Prepare and validate individual matching judgments.")
    parser.add_argument("action", choices=("packets", "attach"))
    parser.add_argument("trace", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--decisions", type=Path)
    args = parser.parse_args()
    trace, refs = read(args.trace), read(args.references)
    if args.action == "attach":
        if args.decisions is None:
            parser.error("--decisions is required for attach")
        output = attach(trace, refs, read(args.decisions))
    else:
        output = packets(trace, refs)
    write(args.output, output)


if __name__ == "__main__":
    main()
