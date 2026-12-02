from studies.measurement.judgments import validate


def positions(answers, ids, label):
    return {reference for key in ids for reference, vote in answers[key]["judgments"].items()
            if vote["label"] == label}


def accumulation(answers, references, order, sizes=(1, 2, 4, 8, 16)):
    validate(answers, references)
    return [{"answers": size, "full_recall": len(positions(answers, order[:size], "full")) / len(references),
             "full_or_partial_recall": len(positions(answers, order[:size], "full") |
                                          positions(answers, order[:size], "partial")) / len(references)}
            for size in sizes if size <= len(order)]


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    from studies.common import read

    parser = argparse.ArgumentParser(description="Count full and partial matches as starting answers are added.")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    data = read(args.input)
    result = [{"discussion": e.get("discussion_id"), "pairing": e.get("track"),
               "recall": accumulation(e["answers"], e["human_reference"], e["starting_answers"])}
              for e in data.get("examples", [data])]
    print(json.dumps(result, indent=2))
