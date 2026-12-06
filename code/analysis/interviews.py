"""Reproduce the comparisons of eight members and the analysis of missed positions."""
import gzip
import json
from itertools import combinations
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[2] / "dataset/checks/interviews.jsonl.gz"
# Odd and even slots come from different model families.
GROUPS = np.array(
    [
        a + b
        for a in combinations(range(0, 16, 2), 4)
        for b in combinations(range(1, 16, 2), 4)
    ]
)
MASKS = (1 << GROUPS).sum(axis=1)


def measure(row):
    support = np.array(row["support"])
    words = np.array(row["words"])
    selected = sum(1 << i for i in row["choose"])
    ranked = sum(1 << i for i in row["rank"])
    total = words[row["choose"]].sum()
    similar = abs(words[GROUPS].sum(axis=1) - total) <= 0.05 * total
    retains = np.ones(len(GROUPS), dtype=bool)
    scores = {}
    for judge in ("gemma", "qwen"):
        decisions = row[judge]
        hits = np.array(decisions["grades"]) == "full"
        # A group covers a position if at least one of its members expressed it.
        positions = hits.astype(int) @ (1 << np.arange(16))
        covered = (MASKS[:, None] & positions) != 0
        retains &= (covered == hits.any(axis=1)).all(axis=1)
        recall = 100 * covered.mean(axis=1)
        chosen = recall[MASKS == selected].item()
        values = dict(
            general=100 * hits[:, :8].any(axis=1).mean(),
            tailored=100 * hits[:, 8:].any(axis=1).mean(),
            selected=chosen,
            random=recall.mean(),
            ranked=recall[MASKS == ranked].item(),
            gain=chosen - recall.mean(),
            length_gain=chosen - recall[similar].mean(),
            literal=100 * np.mean(decisions["literal"]),
        )
        shown = np.array(row["shown"], dtype=bool)
        gain = 100 * (np.array(decisions["half"]) - np.array(decisions["closed"]))
        values["supplied_gain"] = gain[shown].mean()
        values["withheld_gain"] = gain[~shown].mean()
        values["difference_in_gains"] = (
            values["supplied_gain"] - values["withheld_gain"]
        )
        for group, mask in [("one", support == 1), ("several", support > 1)]:
            values["literal_" + group] = (
                100 * np.array(decisions["literal"])[mask].mean()
            )
        for method in ("private", "sharing"):
            full = np.array(decisions[method])
            one = support == 1
            several = support > 1
            if one.any() and several.any():
                values[method + "_one"] = 100 * full[one].mean()
                values[method + "_several"] = 100 * full[several].mean()
                values[method + "_difference"] = (
                    values[method + "_several"] - values[method + "_one"]
                )
        scores.update({judge + " " + k: v for k, v in values.items()})
    scores.update(
        possible=100 * retains.any(),
        selected=100 * retains[MASKS == selected].item(),
        random=100 * retains.mean(),
        similar=100 * retains[similar].mean(),
    )
    return scores


def weights(rows):
    rng = np.random.default_rng(761)
    strata = {}
    for i, row in enumerate(rows):
        strata.setdefault((row["community"], row["quartile"]), []).append(i)
    draws = np.ones((5001, len(rows)))
    for ids in strata.values():
        draws[1:, ids] = rng.multinomial(len(ids), [1 / len(ids)] * len(ids), size=5000)
    draws *= np.array([r["weight"] for r in rows])
    for community in sorted({r["community"] for r in rows}):
        ids = [i for i, r in enumerate(rows) if r["community"] == community]
        draws[:, ids] /= draws[:, ids].sum(axis=1)[:, None]
    return draws / draws.sum(axis=1)[:, None]


def main():
    with gzip.open(DATA, "rt") as f:
        rows = [json.loads(line) for line in f]
    support = [n for r in rows for n in r["support"]]
    print(
        len(rows),
        "discussions,",
        len(support),
        "positions,",
        support.count(1),
        "with one excerpt,",
        support.count(0),
        "without excerpts",
    )
    values = [measure(r) for r in rows]
    print(
        sum(v["possible"] > 0 for v in values),
        "discussions admit one group retaining all positions under both judges",
    )
    keys = sorted(set().union(*(v.keys() for v in values)))
    for n in sorted({sum(k in v for v in values) for k in keys}, reverse=True):
        names = [k for k in keys if sum(k in v for v in values) == n]
        ids = [i for i, v in enumerate(values) if names[0] in v]
        estimates = weights([rows[i] for i in ids]) @ np.array(
            [[values[i][k] for k in names] for i in ids]
        )
        print(n, "discussions. Mean and paired 95% interval")
        for name, column in zip(names, estimates.T):
            lo, hi = np.quantile(column[1:], [0.025, 0.975])
            print(f"{name:28} {column[0]:6.2f}  [{lo:.2f}, {hi:.2f}]")


if __name__ == "__main__":
    main()
