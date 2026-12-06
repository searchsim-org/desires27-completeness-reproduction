"""Count agreement among resolved pairs of judgments."""
import json
from pathlib import Path


def agreement(counts):
    pairs = [(key.split("/"), n) for key, n in counts.items() if "unclear" not in key]
    total = sum(n for _, n in pairs)
    exact = sum(n for (a, b), n in pairs if a == b)
    full = sum(n for (a, b), n in pairs if (a == "full") == (b == "full"))
    both = sum(n for (a, b), n in pairs if a == b == "full")
    return total, exact, full, both


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[2] / "dataset/checks/agreement.json"
    print("Pair, resolved, same grade, agree on full credit, both give full credit")
    for pair, record in json.loads(path.read_text())["comparisons"].items():
        print(pair, *agreement(record["counts"]), sep=", ")
