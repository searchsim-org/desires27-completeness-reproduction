"""Measure whether accepted positive pools identify the human-labeled witness."""
import json
from pathlib import Path
from statistics import mean

from check import POOL_SIZES, ROOT


def main():
    raw = json.loads((ROOT/"predictions.remote.json").read_text())
    result = json.loads((ROOT/"aggregate.json").read_text())
    rows = [r for r in raw if r["partition"]=="evaluate"]
    out = {}
    for n in POOL_SIZES:
        cut = result["validation"][str(n)]["threshold"]
        correct = sum(r["positive_score"]>=cut and r["positive_score"]>max(r["negative_scores"][:n-1])
                      for r in rows)
        selected = sum(max(r["positive_score"], *r["negative_scores"][:n-1])>=cut for r in rows)
        out[n] = {"accepted_positive_pools":selected,"correct_rank_one_witnesses":correct,
                  "evaluation_targets":len(rows),
                  "rank_one_without_threshold":sum(r["positive_score"]>max(r["negative_scores"][:n-1])
                                                   for r in rows)}
    print(json.dumps(out))


if __name__=="__main__":
    main()
