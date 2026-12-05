"""Partition reference positions for the same recorded token-ceiling replay."""
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import mean
import sys

BASE = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
CENSUS = BASE / "rq-development-closure-v1/single-case-census-v1"
sys.path.insert(0, str(BASE / "rq-closure-code-v1"))
from analyze import key


def read(path):
    return json.loads(path.read_text())


def run_cell(plan, cell):
    fold, issue, selector = (cell[k] for k in ("fold", "issue", "selector"))
    members = list(cell["candidate_ids"])
    random.Random(2026112309 + fold).shuffle(members)
    assert len(members) == len(set(members)) == 10
    refs = {r["id"] for r in plan["references"][issue]["references"]}

    def record(kind, member, condition=None):
        if kind == "initial":
            lookup = key(kind, issue, member)
        else:
            roster = selector if condition == "ordinary" else None
            lookup = key(kind, issue, member, roster, condition)
        return plan["sources"][lookup]

    initial = [record("initial", m) for m in members]
    private = [record("update", m, "private") for m in members]
    ordinary = [record("update", m, "ordinary") for m in members]
    bank = {}
    for r in initial + private + ordinary:
        tid = r["task_id"]
        values = read(CENSUS / "decisions" / (tid + ".json"))["values"]
        assert values.keys() <= refs
        bank[tid] = ({ref for ref in refs if values.get(ref) is True},
                     {ref for ref in refs if values.get(ref) is not False})

    def cost(records):
        return sum(r["input_tokens"] + r["output_tokens"] for r in records)

    def prefix(records, cap):
        kept = []
        for r in records:
            if cost(kept) + cost([r]) > cap:
                break
            kept.append(r)
        return kept

    def ids(records):
        return [r["task_id"] for r in initial + records]

    cap = min(cost(private), cost(ordinary))
    starts = [r["task_id"] for r in initial]
    initial_full = set().union(*(bank[t][0] for t in starts))
    initial_possible = set().union(*(bank[t][1] for t in starts))

    def coverage(records):
        all_ids = ids(records)
        full = set().union(*(bank[t][0] for t in all_ids))
        possible = set().union(*(bank[t][1] for t in all_ids))
        new = full - initial_possible
        counts = (len(initial_full), len(new), len(possible - initial_full - new),
                  len(refs - possible))
        assert sum(counts) == len(refs)
        return dict(shares=[100 * count / len(refs) for count in counts],
                    full_recall=100 * len(full) / len(refs),
                    update_tokens=cost(records), turns=len(records))

    split = [coverage(prefix([private[i] if i in group else ordinary[i] for i in range(10)], cap))
             for group in combinations(range(10), 5)]
    return {"fold": fold, "selector": selector, "ceiling": cap,
            "private": coverage(prefix(private, cap)), "discussion": coverage(prefix(ordinary, cap)),
            "split": {"shares": [mean(s["shares"][i] for s in split) for i in range(4)],
                      **{k: mean(s[k] for s in split) for k in ("full_recall", "update_tokens", "turns")}}}


if __name__ == "__main__":
    assert read(CENSUS / "summary.json")["complete"]
    assert not read(CENSUS / "rq-report.json")["reserved_questions_opened"]
    plan = read(CENSUS / "plan.remote.json")
    cells = [run_cell(plan, cell) for cell in plan["generation"]["cells"]]
    assert len(cells) == 15 and len({(c["fold"], c["selector"]) for c in cells}) == 15
    print(json.dumps({"cells": cells, "unit": "question",
                      "token_proxy": "one unit per input or output token",
                      "metric": "archived binary full-position recall",
                      "reference_blind_assignments": True, "reserved_questions_opened": False}, indent=2))
