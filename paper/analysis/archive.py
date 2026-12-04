import csv
from collections import defaultdict
from functools import lru_cache
from statistics import mean

import numpy as np

from comparisons import comparisons, masks, measure
from records import RESULTS, TRACKS, records, scores, metadata


def estimate(groups, nstrata):
    if len(groups) != nstrata:
        return {}
    values = list(next(iter(groups.values()))[0])
    result = np.zeros(len(values))
    draws = np.zeros((2000, 2))
    for j, group in enumerate(groups.values()):
        matrix = np.array([[row[k] for k in values] for row in group])
        result += matrix.mean(axis=0) / nstrata
        # Distinct streams keep strata independent even when their sizes coincide.
        bounds = matrix[
            :, [values.index(k) for k in ["difference_low", "difference_high"]]
        ]
        draws += weights_for(len(group), j) @ bounds / nstrata
    if any(len(g) < 2 for g in groups.values()):
        return dict(zip(values, result))
    return dict(
        zip(values, result),
        ci_low=np.quantile(draws[:, 0], 0.025),
        ci_high=np.quantile(draws[:, 1], 0.975),
    )


@lru_cache(maxsize=24)
def weights_for(n, stratum):
    rng = np.random.default_rng([8471, stratum, n])
    return rng.multinomial(n, np.full(n, 1 / n), size=2000).astype(np.float32) / n


def average(results):
    return {k: mean(r[k] for r in results) for k in results[0]}


def concordant(decisions):
    left, right = [
        {frozenset(g["candidates"]): g for g in groups if g["decision"] == "additional"}
        for groups in decisions.values()
    ]
    result = []
    for key in left.keys() & right.keys():
        a, b = left[key], right[key]
        if a["position"] != b["position"]:
            continue
        witnesses = {}
        for k in a["witnesses"].keys() & b["witnesses"].keys():
            x, y = a["witnesses"][k], b["witnesses"][k]
            if max(x[0], y[0]) <= min(x[1], y[1]):
                witnesses[k] = x
        if witnesses:
            result.append(dict(a, witnesses=witnesses))
    return result


def extra_rows(audit, n):
    decisions = dict(audit["decisions"])
    decisions["both-strict-exploratory"] = concordant(decisions)
    for model, groups in decisions.items():
        accepted = [g for g in groups if g["decision"] == "additional"]
        for limit, methods in audit["memberships"].items():
            count = {
                name: sum(bool(set(keys) & g["witnesses"].keys()) for g in accepted)
                for name, keys in methods.items()
            }
            for b in methods:
                if b == "selective":
                    continue
                a = "selective"
                delta = count[a] - count[b]
                result = dict(
                    difference_low=delta,
                    difference_high=delta,
                    a_count=count[a],
                    b_count=count[b],
                    a_per100=100 * count[a] / n,
                    b_per100=100 * count[b] / n,
                    a_reached10=int(10 * count[a] >= n),
                    b_reached10=int(10 * count[b] >= n),
                    uncertain_groups=sum(g["decision"] == "uncertain" for g in groups)
                    if model != "both-strict-exploratory"
                    else float("nan"),
                )
                yield (
                    ("shared", a, b, limit, model, "additional-count"),
                    "ready",
                    result,
                )


def per_question(record):
    meta = metadata(record)
    n = len(meta["references"])
    if record["additional"]:
        yield from extra_rows(record["additional"], n)
    pairs = defaultdict(list)
    for scope, a, b, limit, pair in comparisons(meta):
        pairs[scope, a, b, limit].append(pair)
    for judge in record["judgments"]:
        votes = scores(record, judge)
        for level, label in [(2, "full"), (1, "full-or-partial")]:
            labels = masks(votes, meta["references"], level)
            for key, repeats in pairs.items():
                outcomes = [measure(pair, labels, n) for pair in repeats]
                status = {s for s, _ in outcomes}
                if "pending" in status:
                    raise ValueError("missing answer")
                    continue
                ready = [r for s, r in outcomes if s == "ready"]
                if not ready:
                    yield (*key, judge, label), "unsupported", None
                    continue
                row = average(ready)
                row["assignments_used"] = len(ready)
                yield (*key, judge, label), "ready", row


def export(out, rows):
    columns = list(dict.fromkeys(k for row in rows for k in row))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(out)


def replay():
    observations = defaultdict(lambda: defaultdict(list))
    for track in TRACKS:
        family = (
            "Overton-medoid"
            if track == "overton"
            else "Gemma-DeepSeek"
            if track.startswith("deepseek")
            else "Gemma-Qwen"
        )
        for r in records(track):
            for key, state, values in per_question(r):
                if state != "ready":
                    continue
                group = (
                    r["community"],
                    r["quartile"] if key[0] == "balanced" else None,
                )
                for subset in (
                    ["all", "previously-unexamined"]
                    if r["prior_use"] is False
                    else ["all"]
                ):
                    observations[(family, subset, *key)][group].append(values)
        print("Read", track, flush=True)
    rows = []
    for key, groups in sorted(observations.items()):
        fields = ["family", "subset", "scope", "a", "b", "limit", "judge", "metric"]
        rows.append(
            dict(
                zip(fields, key),
                paired=sum(map(len, groups.values())),
                **estimate(groups, len(groups))
            )
        )
    return rows


if __name__ == "__main__":
    import math
    from records import ROOT

    out = ROOT / "build/paper/comparisons.csv"
    rows = replay()
    export(out, rows)
    expected = list(csv.DictReader((RESULTS / "comparisons.csv").open()))
    assert len(rows) == len(expected) == 888
    for got, want in zip(rows, expected):
        for k, v in got.items():
            if isinstance(v, str):
                assert v == want[k], (k, v, want[k])
            elif not (
                math.isclose(v, float(want[k]), abs_tol=1e-7)
                or math.isnan(v)
                and math.isnan(float(want[k]))
            ):
                raise ValueError((k, v, want[k], got["family"], got["a"]))
    print("Matched all 888 comparisons")
