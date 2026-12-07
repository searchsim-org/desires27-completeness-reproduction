"""Agreement on whether an answer expresses a reference perspective in full."""
import json
from itertools import combinations
from collections import Counter, defaultdict
from pathlib import Path

from records import records, scores as grades

checks = Path(__file__).resolve().parents[2] / "dataset/checks"


def scores(counts):
    yes, left, right, no = (counts[k] for k in ("FF", "FN", "NF", "NN"))
    n = yes + left + right + no
    observed = (yes + no) / n
    expected = ((yes + left) * (yes + right) + (no + left) * (no + right)) / n**2
    kappa = (observed - expected) / (1 - expected)
    return n, f"{100 * observed:.1f}", f"{kappa:.2f}", yes, yes + left + right


def passages():
    pairs = json.loads((checks / "agreement.json").read_text())["comparisons"]
    others = ["B", "gemma", "qwen"]
    # A left one passage unclear. Remove that same passage from every comparison.
    omitted = {}
    for judge in others:
        counts = pairs["A_" + judge]["counts"]
        missing = [k.split("/")[1] for k, v in counts.items() if k.startswith("unclear/") and v]
        assert len(missing) == 1 and counts["unclear/" + missing[0]] == 1
        omitted[judge] = missing[0]
    for pair, data in pairs.items():
        if "revised" in pair:
            continue
        a, b = pair.split("_")
        counts = Counter(data["counts"])
        if a != "A":
            counts[omitted[a] + "/" + omitted[b]] -= 1
        binary = Counter()
        for labels, n in counts.items():
            assert n >= 0
            if "unclear" not in labels:
                binary["".join("F" if x == "full" else "N" for x in labels.split("/"))] += n
        assert sum(binary.values()) == 17
        yield pair, binary


def exchanges():
    counts = defaultdict(Counter)
    for discussion in records("controlled"):
        if not discussion["reviews"]:
            continue
        labels = defaultdict(dict)
        for review in discussion["reviews"]:
            for grade, value in [("full", "F"), ("other", "N"), ("unclear", "U")]:
                for answer in review[grade]:
                    pair = labels[answer, review["reference"]]
                    assert pair.setdefault(review["judge"], value) == value
        for judge in ("gemma", "qwen"):
            decisions = grades(discussion, judge)
            for (answer, position), pair in labels.items():
                pair[judge] = {2: "F", 1: "N", 0: "N", None: "U"}[decisions[answer][position]]
        for pair in labels.values():
            assert set(pair) == {"gemma", "qwen", "sol", "opus"}
            for a, b in combinations(sorted(pair), 2):
                counts[a, b][pair[a] + pair[b]] += 1
    for (a, b), votes in sorted(counts.items()):
        yield a + "_" + b, votes


def table(rows):
    print("| Judges | Cases | Agreement | Cohen's κ | Both full / either full |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for pair, counts in rows:
        a, b = pair.title().split("_")
        n, percent, kappa, both, either = scores(counts)
        print(f"| {a} and {b} | {n:,} | {percent}% | {kappa} | {both}/{either} |")


if __name__ == "__main__":
    table(passages())
    print()
    table(exchanges())
