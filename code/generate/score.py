"""Score a question with numbered references and anonymous answer IDs."""
import argparse, json
from pathlib import Path
from client import Client
import audit, match, pooled


def run(packet, out, api):
    initial = packet.get("initial", {})
    if initial.keys() & packet["answers"].keys():
        raise ValueError("Each answer needs its own ID")
    all_answers = dict(packet, answers={**initial, **packet["answers"]})
    for judge in ("gemma", "qwen"):
        match.evaluate(
            api, judge, all_answers, out / (judge + ".json"), out / "evidence"
        )
    if packet.get("initial"):
        result = pooled.audit(
            packet["question"],
            packet["references"],
            packet["initial"],
            packet["answers"],
            audit.cached(api, out / "pool"),
        )
        audit.atomic(out / "additional.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error("Use a new output directory")
    run(json.loads(args.input.read_text()), args.out, Client())
