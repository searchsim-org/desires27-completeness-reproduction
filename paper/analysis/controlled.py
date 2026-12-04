import itertools, json
from collections import defaultdict
import numpy as np
from records import RESULTS, records

METHODS = ("access", "no-access", "gemma4-31b-it", "qwen38-27b")


def tokens(rows):
    return sum(x["input_tokens"] + x["output_tokens"] for x in rows)


def words(rows):
    return sum(x["words"] for x in rows)


def views(receipt, answers):
    methods = receipt["methods"]["followups"]
    for k in ("high", "low", "fixed16"):
        yield k, {m: a["prefixes"][k] for m, a in methods.items()}
    high = {m: [answers[i] for i in a["prefixes"]["high"]] for m, a in methods.items()}
    for name, cost in [("spend", tokens), ("words", words)]:
        budget = min(map(cost, high.values()))

        def trim(h):
            used = 0
            for v in h:
                used += cost([v])
                if used > budget:
                    break
                yield v["id"]

        yield name, {m: list(trim(h)) for m, h in high.items()}


def possible(ids, grades):
    low = max([grades[i] or 0 for i in ids] + [0])
    return range(low, 3 if any(grades[i] is None for i in ids) else low + 1)


def stats(start, x, y):
    a, b = max(start, x), max(start, y)
    return np.array(
        [
            int(start == 2),
            int(a == 2),
            int(a == 2 > start),
            int(a >= 1 > start),
            int(a == 2 and start == 1),
            int(a == 2 and start == 0),
            int(start == 1),
            int(start == 0),
            int(a >= 1),
            int(a == 2 > b),
            int(b == 2 > a),
            int(a == 2) - int(b == 2),
            int(a >= 1) - int(b >= 1),
        ]
    )


NAMES = "initial_full cumulative_full new_full new_any completed_partial previously_absent initial_partial initial_absent cumulative_any only_here only_there difference_full difference_any".split()


def bounds(start, left, right, grades):
    both = set(left) & set(right)
    outcomes = np.array(
        [
            stats(s, max(b, x), max(b, y))
            for s, b, x, y in itertools.product(
                *(
                    possible(ids, grades)
                    for ids in (start, both, set(left) - both, set(right) - both)
                )
            )
        ]
    )
    return np.stack([outcomes.min(axis=0), outcomes.max(axis=0)], axis=-1)


def wide():
    return np.array(
        [[(0 if not k.startswith("difference") else -100), 100] for k in NAMES], float
    )


def summarize(row, judge):
    receipt = dict(row, ceilings=[54000, 84000])
    methods = row["methods"]["followups"]
    starts = methods["access"]["initial"]
    assert all(v["initial"] == starts for v in methods.values())
    charge = methods["access"]["initial_setup_tokens"]
    answers = {k: dict(v, id=k) for k, v in row["calls"].items()}
    grades = [
        {k: hits.get(r, [0])[0] for k, hits in row["judgments"][judge].items()}
        for r in row["references"]
    ]
    assert all(g in (None, 0, 1, 2) for d in grades for g in d.values())
    out = {}
    for label, view in views(receipt, answers):
        cap = None if label == "fixed16" else receipt["ceilings"][int(label != "low")]
        if cap and charge > cap:
            continue
        for m in METHODS:
            other = "access" if m != "access" else "no-access"
            for peer in METHODS[1:] if m == "access" else [other]:
                x, y = view[m], view[peer]
                data = sum(bounds(starts, x, y, d) for d in grades) * 100 / len(grades)
                h = [answers[k] for k in x]
                cost = charge + tokens(h)
                assert not cap or cost <= cap
                repeat = []
                for threshold in [1, 2]:
                    lo = hi = 0
                    for d in grades:
                        for high in (False, True):
                            hit = (
                                lambda k: (d[k] if d[k] != None else 2 * high)
                                >= threshold
                            )
                            n = sum(map(hit, x))
                            extra = max(0, n - int(not any(map(hit, starts))))
                            if high:
                                hi += extra
                            else:
                                lo += extra
                    repeat.append([lo, hi])
                out[label, m, peer] = (
                    data,
                    dict(
                        replies=len(h),
                        words=words(h),
                        total_tokens=cost,
                        unused=None if cap is None else cap - cost,
                        stopped_at_limit=sum(a["stop"] == "length" for a in h),
                        repeat_any=repeat[0],
                        repeat_full=repeat[1],
                        unknown=sum(d[k] is None for d in grades for k in starts + x),
                    ),
                )
    return out


def bootstrap(rows, seed=20261203, n=10000):
    rng = np.random.default_rng(seed)
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["community"], r["quartile"]].append(i)
    w = np.zeros((n + 1, len(rows)))
    for idx in groups.values():
        w[0, idx] = 1
        w[1:, idx] = rng.multinomial(len(idx), [1 / len(idx)] * len(idx), size=n)
    w *= np.array([r["weight"] for r in rows])
    communities = sorted({r["community"] for r in rows})
    for c in communities:
        idx = [i for i, r in enumerate(rows) if r["community"] == c]
        w[:, idx] /= w[:, idx].sum(axis=1)[:, None] * len(communities)
    return w


def aggregate(rows, records, w, key):
    present = [i for i, d in enumerate(records) if key in d]
    raw = np.stack([d[key][0] if key in d else wide() for d in records])
    alpha = 0.05 / (6 if key[0] == "high" and key[1] == "access" else 2)
    draws = (w @ raw.reshape(len(rows), -1)).reshape(-1, len(NAMES), 2)
    limits = np.stack(
        [
            np.quantile(draws[1:, :, 0], alpha, axis=0),
            np.quantile(draws[1:, :, 1], 1 - alpha, axis=0),
        ],
        -1,
    )
    report = dict(
        included=len(present),
        missing_or_infeasible=len(rows) - len(present),
        bounds=dict(zip(NAMES, draws[0].tolist())),
        intervals=dict(zip(NAMES, limits.tolist())),
    )
    k = NAMES.index("difference_full")
    report["by_community"] = {}
    for c in {r["community"] for r in rows}:
        idx = [i for i, r in enumerate(rows) if r["community"] == c]
        z = w[:, idx] @ raw[idx, k, :] / w[:, idx].sum(axis=1)[:, None]
        report["by_community"][c] = dict(
            effect=z[0].tolist(),
            exploratory95=[np.quantile(z[1:, 0], 0.025), np.quantile(z[1:, 1], 0.975)],
        )
    report["question_percentiles_10_50_90"] = np.percentile(
        raw[:, k, :], [10, 50, 90], axis=0
    ).tolist()
    if present:
        summary = {}
        for name in records[present[0]][key][1]:
            a = [records[i][key][1][name] for i in present]
            if a[0] is not None:
                summary[name] = np.average(a, axis=0, weights=w[0, present]).tolist()
        report["observed_only"] = summary
    return report


def check(judge, rows, w, results):
    expected = json.loads((RESULTS / f"study-{judge}-summary.json").read_text())[
        "comparisons"
    ]
    actual = {"/".join(k): aggregate(rows, results, w, k) for k in results[0]}
    assert actual.keys() == expected.keys()
    for key, d in actual.items():
        for field in ["bounds", "intervals"]:
            for name, values in d[field].items():
                np.testing.assert_allclose(
                    values, expected[key][field][name], atol=1e-7
                )
    return actual


if __name__ == "__main__":
    from records import ROOT

    out = ROOT / "build/paper"
    out.mkdir(parents=True, exist_ok=True)
    rows = list(records("controlled"))
    assert len(rows) == 300
    w = bootstrap(rows)
    for judge in ["gemma", "qwen"]:
        result = check(judge, rows, w, [summarize(r, judge) for r in rows])
        (out / f"{judge}.json").write_text(json.dumps(result, indent=2))
        print(judge, "matched", len(result), "comparisons")
