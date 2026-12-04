"""Recount independent decisions, preserving the two sampling designs."""
from collections import Counter, defaultdict
from records import records


def review(tracks, controlled):
    totals = Counter()
    for track in tracks:
        for d in records(track):
            if not d["reviews"]:
                continue
            methods = d["methods"]["followups"]
            m = methods["access" if controlled else "shared--critique"]
            starts = {d["calls"][k]["answer"] for k in m["initial"]}
            labels = defaultdict(dict)
            for row in d["reviews"]:
                target = row["reference"]
                for grade in ("full", "unclear", "other"):
                    for a in row[grade]:
                        votes = labels[target, a]
                        assert votes.setdefault(row["judge"], grade) == grade
            totals["questions"] += 1
            targets = {r for r, a in labels}
            totals["positions"] += len(targets)
            for j in ("sol", "opus"):
                totals[j + "_initial"] += sum(
                    any(labels[r, k][j] == "full" for k in starts) for r in targets
                )
            for votes in labels.values():
                totals[votes["sol"] + "/" + votes["opus"]] += 1
    print(dict(totals))
    return totals


if __name__ == "__main__":
    a = review(["controlled"], True)
    b = review(["balanced", "gateway-supplement"], False)
    assert (a["questions"], a["positions"], a["full/full"]) == (12, 48, 79)
    assert (b["positions"], b["sol_initial"], b["opus_initial"]) == (48, 32, 26)
