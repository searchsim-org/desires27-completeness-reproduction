"""Count distinct additional positions under each judge and their intersection."""
import json
import numpy as np
from controlled import bootstrap
from records import records, RESULTS


def totals(row):
    decisions = row["additional"]["decisions"]
    accepted = {
        j: {
            frozenset(g["candidates"]): set(g["witnesses"])
            for g in groups
            if g["decision"] == "additional"
        }
        for j, groups in decisions.items()
    }
    a, b = accepted.values()
    accepted["strict"] = {k: a[k] & b[k] for k in a.keys() & b.keys()}
    out = {}
    for limit in ["low", "high"]:
        for judge, groups in accepted.items():
            values = {}
            for m, seq in row["methods"]["followups"].items():
                visible = set(seq["prefixes"][limit])
                values[m] = sum(bool(visible & hits) for hits in groups.values())
            out[f"{limit}/{judge}/count"] = values
    return out


if __name__ == "__main__":
    rows = list(records("controlled"))
    w = bootstrap(rows)
    counts = list(map(totals, rows))
    expected = json.loads((RESULTS / "study-additional-summary.json").read_text())[
        "observed_only"
    ]
    for key, methods in counts[0].items():
        means = {}
        for m in methods:
            estimates = w @ np.array([d[key][m] for d in counts])
            interval = np.quantile(estimates[1:], [0.025, 0.975])
            np.testing.assert_allclose(
                [estimates[0], *interval], expected[key][m], atol=1e-7
            )
            means[m] = round(float(estimates[0]), 3)
        print(key, means)
