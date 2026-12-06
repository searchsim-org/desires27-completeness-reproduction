from dataclasses import dataclass


@dataclass
class Sample:
    start: tuple
    later: tuple
    tokens: int
    words: int
    calls: int
    trace_ended: int


def take(keys, calls, limit, unit="tokens"):
    used, selected = 0, []
    for key in keys:
        used += calls[key][unit]
        if used > limit:
            break
        selected.append(key)
    return selected


def sample(calls, published, charged=None, initial=(), ended=False):
    if charged is None:
        charged = published
    return Sample(
        tuple(calls[k]["id"] for k in initial),
        tuple(calls[k]["id"] for k in published),
        sum(calls[k]["tokens"] for k in charged),
        sum(calls[k]["words"] for k in published),
        len(charged),
        int(ended),
    )


def follow(calls, method, limit):
    used = take(method["followup_calls"], calls, limit)
    published = [k for k in method["answers"] if k in used]
    return sample(
        calls,
        published,
        method["initial_setup_calls"] + used,
        method["initial"],
        used == method["followup_calls"],
    )


def comparisons(meta):
    calls, methods = meta["calls"], meta["methods"]
    followups = methods["followups"]
    main = ["shared--" + m for m in ["rotation", "selective", *meta["models"]]]
    pairs = [(main[1], other) for other in [main[0], *main[2:]]]
    if "shared--critique" in followups:
        pairs.append(("shared--critique", main[1]))
    if "profiles" in methods:
        for choice in ["random", "individual", "complementary"]:
            pairs.append((choice + "--ordinary", choice + "--private"))
        pairs.extend(
            [
                ("random--facilitated", "random--ordinary"),
                ("random--recent", "random--private"),
                ("random--gap-directed", "random--fixed-aspects"),
            ]
        )
    for a, b in pairs:
        ma, mb = followups[a], followups[b]
        assert (
            ma["initial"] == mb["initial"]
            and ma["initial_setup_calls"] == mb["initial_setup_calls"]
        )
        scope = "shared" if a in main or a == "shared--critique" else "balanced"

        def pair(limit):
            return follow(calls, ma, limit), follow(calls, mb, limit)

        for limit in [4000, 11000]:
            yield scope, a, b, str(limit), pair(limit)
            names = main if a == main[1] else [a, b]

            def spend(name):
                keys = take(followups[name]["followup_calls"], calls, limit)
                return sum(calls[k]["tokens"] for k in keys)

            yield scope, a, b, "common-" + str(limit), pair(min(map(spend, names)))
        yield scope, a, b, "all-recorded", pair(float("inf"))
    if "profiles" not in methods:
        return
    profiles = methods["profiles"]
    for model in meta["models"]:
        numbered = [model + "-" + str(i) for i in range(3)]
        for a, b in [
            (numbered[1], numbered[0]),
            (numbered[2], numbered[1]),
            (numbered[2], numbered[0]),
            ("mixed", numbered[2]),
        ]:
            yield (
                "balanced",
                a,
                b,
                "profiles",
                (sample(calls, profiles[a]), sample(calls, profiles[b])),
            )

    def selection(choice):
        f = followups[choice + "--private"]
        return sample(calls, f["initial"], f["initial_setup_calls"])

    for a, b in [
        ("complementary", "individual"),
        ("complementary", "random"),
        ("individual", "random"),
    ]:
        yield "balanced", a, b, "selection", (selection(a), selection(b))
    for stem, group in methods["independent"].items():
        model = stem.removeprefix("explore-").rsplit("-", 1)[0]
        independent = group["independent"]
        for n in [2, 4, 8, 16]:
            yield (
                "balanced",
                model + " independent " + str(n),
                model + " independent " + str(n // 2),
                "size",
                (sample(calls, independent[:n]), sample(calls, independent[: n // 2])),
            )
        for other in ["one_reply", "across_turns"]:
            keys = [independent, group[other]]
            for unit in ["words", "tokens"]:
                limit = min(sum(calls[k][unit] for k in seq) for seq in keys)
                result = tuple(
                    sample(calls, take(seq, calls, limit, unit)) for seq in keys
                )
                yield (
                    "balanced",
                    model + " independent",
                    model + " " + other,
                    unit,
                    result,
                )


def masks(scores, references, level):
    index = {ref: 1 << i for i, ref in enumerate(references)}
    result = {}
    for key, grades in scores.items():
        if set(grades) - index.keys():
            raise ValueError("Unknown reference ID")
        if set(grades) != index.keys():
            continue
        low = high = 0
        for ref, g in grades.items():
            if g is not None and (type(g) is not int or g not in [0, 1, 2]):
                raise ValueError("Unexpected grade")
            if g is None or g >= level:
                high |= index[ref]
            if g is not None and g >= level:
                low |= index[ref]
        result[key] = (low, high)
    return result


def coverage(labels, keys):
    low = high = 0
    for key in keys:
        certain, possible = labels[key]
        low |= certain
        high |= possible
    return low, high


def unique(labels, positive, excluded):
    lo, hi = coverage(labels, set(positive) - set(excluded))
    other_lo, other_hi = coverage(labels, excluded)
    return (lo & ~other_hi).bit_count(), (hi & ~other_lo).bit_count()


def measure(pair, labels, n):
    a, b = pair
    assert a.start == b.start
    if not a.start and (not a.later or not b.later):
        return "unsupported", None
    if not set(a.start + a.later + b.later) <= labels.keys():
        return "pending", None
    first = unique(labels, a.later, a.start + b.later)
    second = unique(labels, b.later, b.start + a.later)
    scale = 100 / n
    result = {
        "difference_low": (first[0] - second[1]) * scale,
        "difference_high": (first[1] - second[0]) * scale,
    }
    bounds = {"start": unique(labels, a.start, ())}
    for name, item in [("a", a), ("b", b)]:
        bounds[name + "_added"] = unique(labels, item.later, item.start)
        bounds[name + "_total"] = unique(labels, item.start + item.later, ())
        result.update(
            {
                name + "_tokens": item.tokens,
                name + "_words": item.words,
                name + "_replies": len(item.later),
                name + "_trace_ended": item.trace_ended,
            }
        )
        for side in [0, 1]:
            result[name + "_reached90_" + ["low", "high"][side]] = int(
                10 * coverage(labels, item.start + item.later)[side].bit_count()
                >= 9 * n
            )
    for name, (lo, hi) in bounds.items():
        result[name + "_low"] = lo * scale
        result[name + "_high"] = hi * scale
    return "ready", result
