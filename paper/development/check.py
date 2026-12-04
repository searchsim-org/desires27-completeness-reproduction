"""Recompute development recall, expenditure, support checks and independent review."""
import csv, json, random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

D = Path(__file__).resolve().parent / "data"
J = ("gemma4-31b-it", "qwen38-27b")


def read(name):
    return json.loads((D / (name + ".json")).read_text())


def covered(q, ids):
    return {
        i
        for k in ids
        for i, (a, b) in enumerate(zip(*(q["calls"][k][j] for j in J)))
        if a == b == 2
    }


def compare(qs):
    for row in csv.reader((D / "results.csv").read_text().splitlines()[1:]):
        m = row[0]
        recall = []
        for t in [0, 8, 16, 32]:
            values = []
            for q in qs:
                ids = q["start"] + q["methods"][m]["answers"][:t]
                values.append(len(covered(q, ids)) / len(q["calls"][ids[0]][J[0]]))
            recall.append(round(100 * mean(values), 2))
        cost = round(
            mean(
                q["setup"]
                + sum(q["calls"][k]["tokens"] for k in q["methods"][m]["calls"])
                for q in qs
            )
        )
        assert recall == list(map(float, row[1:5])) and cost == int(row[-1]), (
            m,
            recall,
            cost,
        )
        print(m, recall, cost)


def reference(qs):
    merged = []
    restricted = []
    counts = Counter()
    for q, rows in zip(qs, read("sources"), strict=True):
        start = covered(q, q["start"])
        pairs = [
            {tuple(sorted((i, k))) for i, r in enumerate(rows) for k in (r[j] or [])}
            for j in J
        ]
        groups = [{i} for i in range(len(rows))]
        for i, k in pairs[0] & pairs[1]:
            groups[i] |= groups[k]
            groups[k] = groups[i]
        merged.append(mean(bool(g & start) for g in set(map(frozenset, groups))))
        good = [
            {
                i
                for i, r in enumerate(rows)
                if all(r[j + a] in ["one", "several"] for j in J)
            }
            for a in "01"
        ]
        both = good[0] & good[1]
        counts.update(
            pairs=len(pairs[0] & pairs[1]),
            comments=len(good[0]),
            opinions=len(good[1]),
            both=len(both),
        )
        if both:
            restricted.append(len(both & start) / len(both))
    print(counts, mean(merged), mean(restricted))
    assert counts == dict(pairs=5, comments=83, opinions=116, both=78)
    assert [round(100 * mean(x), 1) for x in [merged, restricted]] == [13.3, 28.5]


def review(rows):
    labels = Counter()
    effects = []
    changed = 0
    for q in rows:
        start, recent, private = map(set, q["stages"])
        total = sum(p["weight"] for p in q["positions"])
        differences = [0.0, 0.0]
        for p in q["positions"]:
            labels.update(
                (a == "full", b == "full")
                for a, b in zip(p["sol"], p["opus"], strict=True)
            )
            directions = []
            for j, name in enumerate(["sol", "opus"]):
                full = {i for i, g in enumerate(p[name]) if g == "full"}
                delta = (
                    0
                    if start & full
                    else int(bool(private & full)) - int(bool(recent & full))
                )
                directions.append(delta)
                differences[j] += 100 * p["weight"] * delta / total
            changed += directions[0] != directions[1]
        effects.append(differences)
    means = [round(mean(v), 2) for v in zip(*effects)]
    if len(rows) == 36:
        assert means == [2.78, -0.69] and changed == 7 and labels[True, True] == 117
        assert sum(labels.values()) - labels[False, False] == 321
    else:
        assert means == [4.18, 7.48]
    print(len(rows), labels, changed, means)


def passages():
    sample = [(a, b) for _, group, a, b in read("passages") if group != "accepted"]
    assert (
        len(sample) == 60
        and sum((a == "full") == (b == "full") for a, b in sample) == 45
    )
    print("Full versus other agreement: 45/60")


def additions(qs):
    accepted = set()
    submitted = set()
    for q, k, methods, label in read("additional"):
        for m in methods:
            submitted.add((q, k, m))
            if label == "accept":
                accepted.add((q, k, m))
    assert Counter(m for q, k, m in submitted) == dict(private=152, recent=166)
    assert Counter(m for q, k, m in accepted) == dict(private=62, recent=72)
    for i, v in enumerate(read("census")["per_discussion"], 1):
        assert all(
            sum(q == i and name == m for q, k, name in accepted) == n
            for m, n in v.items()
        )

    groups = defaultdict(list)
    for q, v in zip(qs, read("census")["per_discussion"], strict=True):
        groups[q["community"]].append(v["recent"] - v["private"])
    rng = random.Random(73119)
    draws = sorted(
        mean(mean(rng.choices(g, k=len(g))) for g in groups.values())
        for _ in range(10000)
    )
    print(groups, draws[249], draws[9749])
    assert [draws[249], draws[9749]] == read("addition_difference")["interval"]


if __name__ == "__main__":
    qs = [read(f"question-{i:02}") for i in range(1, 13)]
    passages()
    compare(qs)
    reference(qs)
    review(read("reviews")[:36])
    review(read("reviews")[36:])
    additions(qs)
