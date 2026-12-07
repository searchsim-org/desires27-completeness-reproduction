import csv
from pathlib import Path
import numpy as np


def check(path):
    rows = list(csv.DictReader(path.with_name(path.stem + "-questions.csv").open()))
    assert len({r["question"] for r in rows}) == len(rows) == 300
    groups = {}
    for i, r in enumerate(rows):
        groups.setdefault((r["community"], r["quartile"]), []).append(i)
    assert len(groups) == 12 and all(len(g) == 25 for g in groups.values())
    rng = np.random.default_rng(20261203)
    w = np.ones((10001, 300))
    for g in groups.values():
        w[1:, g] = rng.multinomial(25, [0.04] * 25, size=10000)
    w *= np.array([float(r["weight"]) for r in rows])
    for c in set(r["community"] for r in rows):
        ids = [i for i, r in enumerate(rows) if r["community"] == c]
        w[:, ids] /= 3 * w[:, ids].sum(1, keepdims=True)
    stats = list(csv.DictReader(path.open()))
    keys = [
        "/".join(s[k] for k in ("allowance", "measure", "comparison")) for s in stats
    ]
    x = np.array([[float(r[k]) for k in keys] for r in rows])
    d = dict(zip(keys, x.T))
    for budget in ("high", "low", "fixed16"):
        for judge in ("gemma", "qwen"):

            def col(m, c):
                return d[f"{budget}/{judge}_{m}/{c}"]

            for group in ("random", "selected"):
                for method in ("private", "sharing"):
                    c = group + "_" + method
                    assert np.allclose(
                        col("initial", c) + col("added", c), col("full", c)
                    )
            assert np.allclose(
                col("full", "interaction"),
                col("full", "selected_sharing")
                - col("full", "selected_private")
                - col("full", "random_sharing")
                + col("full", "random_private"),
            )
    draws = w @ x
    expected = np.array([[float(s[k]) for k in ("mean", "low", "high")] for s in stats])
    assert np.allclose(
        np.vstack([draws[0], np.quantile(draws[1:], [0.025, 0.975], axis=0)]).T,
        expected,
        atol=1e-9,
        rtol=0,
    )
    print(path, len(stats), "verified")


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[2] / "dataset/selection"
    for name in ("full.csv", "repeat.csv"):
        check(folder / name)
