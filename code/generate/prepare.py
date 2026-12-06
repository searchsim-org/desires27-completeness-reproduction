"""Collect eligible public replies after a common start. Keep method names out of scoring."""
import argparse, json
from hashlib import sha256
from pathlib import Path


def prepare(folder, question, references):
    def read(key):
        return json.loads((folder / (key + ".json")).read_text())

    methods = read("receipt")["methods"]["followups"]
    controlled = "access" in methods
    if not controlled:
        methods = {
            k: v
            for k, v in methods.items()
            if k.startswith("shared--") and k != "shared--critique"
        }
    starts = next(iter(methods.values()))["initial"]
    assert all(m["initial"] == starts for m in methods.values())

    def hidden(k):
        return sha256(k.encode()).hexdigest()

    def eligible(m, level):
        if controlled:
            return m["prefixes"][level]
        left = {"low": 4000, "high": 11000}[level]
        keys = []
        for k in m["followup_calls"]:
            u = read(k)["usage"]
            left -= u["prompt_tokens"] + u["completion_tokens"]
            if left < 0:
                break
            if k in m["answers"]:
                keys.append(k)
        return keys

    groups = {
        level: {
            name: list(map(hidden, eligible(m, level))) for name, m in methods.items()
        }
        for level in ["low", "high"]
    }
    later = set().union(*(eligible(m, "high") for m in methods.values()))

    def texts(keys):
        return {hidden(k): read(k)["text"] for k in sorted(keys, key=hidden)}

    return dict(
        question=question,
        references=references,
        initial=texts(starts),
        answers=texts(later),
        memberships=groups,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("question", type=Path)
    p.add_argument("references", type=Path)
    args = p.parse_args()
    case = json.loads(args.question.read_text())
    refs = json.loads(args.references.read_text())
    print(
        json.dumps(
            prepare(args.folder, case["question"], refs["references"]),
            ensure_ascii=False,
        )
    )
