import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "dataset/repeats"


def measures(state):
    pp, ps, sp, ss = [int(bool(state & mask)) for mask in (5, 9, 6, 10)]
    mixed = (ps + sp) / 2
    same = (pp + ss) / 2
    return dict(
        PP=pp,
        PS=ps,
        SP=sp,
        SS=ss,
        mixed=mixed,
        same=same,
        primary=mixed - same,
        PS_minus_PP=ps - pp,
        SP_minus_SS=sp - ss,
        mixed_minus_PP=mixed - pp,
        mixed_minus_SS=mixed - ss,
        added_PP=pp - int(bool(state & 1)),
        added_PS=ps - int(bool(state & 1)),
        added_SP=sp - int(bool(state & 2)),
        added_SS=ss - int(bool(state & 2)),
    )


def weights(rows):
    rng = np.random.default_rng(20261203)
    sampling_groups = defaultdict(list)
    for i, r in enumerate(rows):
        sampling_groups[r["community"], r["quartile"]].append(i)
    assert len(sampling_groups) == 12 and {len(s) for s in sampling_groups.values()} == {25}
    w = np.ones((10001, len(rows)))
    for group in sampling_groups.values():
        w[1:, group] = rng.multinomial(
            len(group), [1 / len(group)] * len(group), size=10000
        )
    w *= np.array([float(r["weight"]) for r in rows])
    for c in "ABC":
        indexes = [i for i, r in enumerate(rows) if r["community"] == c]
        w[:, indexes] /= 3 * w[:, indexes].sum(axis=1)[:, None]
    return w


def reconstruct(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[int(r["discussion"])].append(r)
    assert set(groups) == set(range(1, 301))
    ordered = [groups[i] for i in sorted(groups)]
    meta = [g[0] for g in ordered]
    w = weights(meta)
    names = list(measures(0))
    values = np.array([list(measures(i).values()) for i in range(16)])
    confirmed = []
    bounds = []
    costs = []
    for g, r in zip(ordered, meta):
        n = int(r["references"])
        assert sum(int(x["count"]) for x in g) == n
        confirmed_total = np.zeros(len(names))
        total = np.zeros((len(names), 2))
        for x in g:
            states = list(map(int, x["states"].split()))
            # A match is confirmed only if it occurs in every possible assignment.
            confirmed_state = np.bitwise_and.reduce(states)
            confirmed_total += int(x["count"]) * values[confirmed_state]
            a = values[states]
            total += int(x["count"]) * np.stack((a.min(axis=0), a.max(axis=0)), axis=1)
        confirmed.append(100 * confirmed_total / n)
        bounds.append(100 * total / n)
        costs.append(
            [
                sum(int(r[k]) for k in ("interviews", "first", old, new))
                for old in ("original_private", "original_sharing")
                for new in ("repeat_private", "repeat_sharing")
            ]
        )
    draws = (w @ np.reshape(bounds, (300, -1))).reshape(10001, len(names), 2)
    out = {"tokens": dict(zip(("PP", "PS", "SP", "SS"), (w[0] @ costs).tolist()))}
    estimates = w[0] @ np.asarray(confirmed)
    for j, k in enumerate(names):
        level = 0.95
        if meta[0]["comparison"] == "fixed16" and meta[0]["match"] == "full":
            if k == "primary":
                level = 0.975
            if k in ("PS_minus_PP", "SP_minus_SS"):
                level = 0.9875
        p = (1 - level) / 2
        out[k] = dict(
            estimate=estimates[j],
            bounds=draws[0, j].tolist(),
            ci=[np.quantile(draws[1:, j, 0], p), np.quantile(draws[1:, j, 1], 1 - p)],
            level=level,
        )
    return out


def main():
    groups = defaultdict(list)
    for p in sorted(ROOT.glob("*.csv.gz")):
        with gzip.open(p, "rt", encoding="utf-8", newline="") as stream:
            for r in csv.DictReader(stream):
                groups[r["comparison"], r["judge"], r["match"]].append(r)
    if not groups:
        raise FileNotFoundError("No discussion counts found")
    print(
        json.dumps(
            {"/".join(k): reconstruct(rows) for k, rows in groups.items()}, indent=2
        )
    )


if __name__ == "__main__":
    main()
