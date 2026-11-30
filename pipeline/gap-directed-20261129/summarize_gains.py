"""Summarize by procedure discovery and exact realized costs for the paired development replay."""
import json
from statistics import mean

from measure import ARMS, data, v


def main():
    pairs, spending = data()
    result = {"questions": len({q for q, _ in pairs}), "pair_count": len(pairs),
              "fallback_pairs": sum(row["fallback"] for row in spending),
              "router_mean_input_plus_output": mean(row["router_tokens"] for row in spending),
              "reply_caps": {arm: mean(row[f"{arm}_reply_cap"] for row in spending)
                             for arm in ("directed", "fixed")},
              "discovery": {}}
    for arm in ARMS:
        metrics = {}
        for name, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
            gains = []
            for d in pairs.values():
                values = [[t * (1 - s) for t in v(d[arm][ref], accepted) for s in v(first, accepted)]
                          for ref, first in d["start"].items()]
                gains.append([100 * mean(fn(x) for x in values) for fn in (min, max)])
            metrics[name] = [mean(x[i] for x in gains) for i in (0, 1)]
        result["discovery"][arm] = {"new_recall_pp": metrics,
                                    "mean_tokens": mean(row[arm] for row in spending)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
