"""Replay a predeclared half-private schedule without changing archived contexts."""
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
from core import bounds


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

    def contrast(left, right):
        return [100 * v / len(refs) for v in bounds(
            bank, [ids(left), ids(right)], refs, lambda a, b: a - b)]

    def evaluate(mode):
        cap = min(cost(private), cost(ordinary))
        conditions = [prefix(p, cap) for p in (private, ordinary)] if mode == "equal_token_cap" else [private, ordinary]
        rows = []
        for assignment in combinations(range(10), 5):
            mixed = [private[i] if i in assignment else ordinary[i] for i in range(10)]
            if mode == "equal_token_cap":
                mixed = prefix(mixed, cap)
            rows.append({
                "against_private": contrast(mixed, conditions[0]),
                "against_ordinary": contrast(mixed, conditions[1]),
                "tokens": cost(mixed),
                "turns": len(mixed),
            })
        return {
            **{label: [mean(r[label][j] for r in rows) for j in (0, 1)]
               for label in ("against_private", "against_ordinary")},
            "initial_tokens": cost(initial),
            "update_cap": cap if mode == "equal_token_cap" else None,
            "update_tokens": [cost(r) for r in conditions] + [mean(r["tokens"] for r in rows)],
            "update_turns": [len(r) for r in conditions] + [mean(r["turns"] for r in rows)],
            "mixed_assignments": len(rows),
        }

    return {"fold": fold, "selector": selector, "reference_count": len(refs),
            **{mode: evaluate(mode) for mode in ("ten_updates", "equal_token_cap")}}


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
