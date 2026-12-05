"""Count additions for each judge and under both agreement rules in Table 1."""
import json
import numpy as np
from controlled import bootstrap
from records import records, RESULTS


def common_count(left, right, visible):
    """Maximum one-to-one pairing with a shared proposal and eligible reply."""
    neighbors = {
        a: [b for b in right if a & b and left[a] & right[b] & visible]
        for a in left
    }
    paired = {}

    def assign(a, seen):
        for b in neighbors[a]:
            if b in seen:
                continue
            seen.add(b)
            if b not in paired or assign(paired[b], seen):
                paired[b] = a
                return True
        return False

    for a in left:
        assign(a, set())
    return len(paired)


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
        out[f"{limit}/common/count"] = {
            m: common_count(a, b, set(seq["prefixes"][limit]))
            for m, seq in row["methods"]["followups"].items()
        }
    return out


if __name__ == "__main__":
    rows = list(records("controlled"))
    w = bootstrap(rows)
    counts = list(map(totals, rows))
    expected = json.loads((RESULTS / "study-additional-summary.json").read_text())[
        "observed_only"
    ]
    common = json.loads((RESULTS / "study-additional-overlap.json").read_text())[
        "observed_only"
    ]
    for key, methods in counts[0].items():
        limit, rule, _ = key.split("/")
        target = common[limit] if rule == "common" else expected[key]
        draws = {m: w @ np.array([d[key][m] for d in counts]) for m in methods}
        if rule == "common":
            for m in methods:
                if m != "access":
                    draws[f"access minus {m}"] = draws["access"] - draws[m]
        means = {}
        for m, estimates in draws.items():
            interval = np.quantile(estimates[1:], [0.025, 0.975])
            np.testing.assert_allclose(
                [estimates[0], *interval], target[m], atol=1e-7
            )
            means[m] = round(float(estimates[0]), 3)
        print(key, means)
