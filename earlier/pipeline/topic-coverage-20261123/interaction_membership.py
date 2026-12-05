"""Estimate topic-coverage differences across the complete archived membership by interaction experiment."""
from collections import defaultdict
import json
import os
from pathlib import Path
from statistics import mean
import sys

RUN = Path(__file__).resolve().parent
BASE = RUN.parent
CENSUS = BASE / "rq-development-closure-v1/single-case-census-v1"
sys.path.insert(0, str(BASE / "rq-closure-code-v1"))
from analyze import key
from core import bounds

CONDITIONS = ("private", "ordinary", "facilitated")


def load(path):
    return json.loads(path.read_text())


def main():
    assert os.environ.get("SLURM_JOB_ID") and load(CENSUS / "summary.json")["complete"]
    plan = load(CENSUS / "plan.remote.json")
    cells = plan["generation"]["cells"]
    assert len(cells) == 15
    groups, refs, bank = {}, {}, {}
    for cell in cells:
        fold, issue, s = (cell[k] for k in ("fold", "issue", "selector"))
        frame = {r["id"] for r in plan["references"][issue]["references"]}
        refs[fold] = frame
        candidates = cell["candidate_ids"]
        initial = [plan["sources"][key("initial", issue, c)]["task_id"] for c in candidates]
        groups[fold, s, "initial"] = initial
        for condition in CONDITIONS:
            selected = None if condition == "private" else s
            updates = [plan["sources"][key("update", issue, c, selected, condition)]["task_id"]
                       for c in candidates]
            groups[fold, s, condition] = initial + updates
            for tid in set(initial + updates) - bank.keys():
                values = load(CENSUS / "decisions" / (tid + ".json"))["values"]
                assert values.keys() <= frame
                bank[tid] = ({r for r in frame if values.get(r) is True},
                             {r for r in frame if values.get(r) is not False})
    report = defaultdict(dict)
    for s in ("random", "top_individual"):
        for condition in CONDITIONS:
            totals, incremental = [], []
            for fold in range(5):
                cf = groups[fold, "complementary", condition]
                bf = groups[fold, s, condition]
                ci = groups[fold, "complementary", "initial"]
                bi = groups[fold, s, "initial"]
                n = len(refs[fold])
                totals.append([100 * v / n for v in bounds(bank, [cf, bf], refs[fold], lambda a, b: a-b)])
                incremental.append([100*v/n for v in bounds(bank, [cf, ci, bf, bi], refs[fold],
                                       lambda a, i, b, j: (a-i)-(b-j))])
            report[s][condition] = {"cumulative_difference": [mean(t[i] for t in totals) for i in (0, 1)],
                                     "round_added_difference": [mean(t[i] for t in incremental) for i in (0, 1)],
                                     "by_question_cumulative": totals,
                                     "by_question_added": incremental}
    with (RUN / "interview-interaction-aggregate.json").open("x") as f:
        json.dump({"comparison": "archived coverage-selected membership minus comparator",
                   "questions": 5, "scope": "archived binary census of initial plus member updates",
                   "contrasts": report, "reserved_questions_opened": False}, f, indent=2)
    print(json.dumps({"selection_interaction_contrasts": 12, "questions": 5}))


if __name__ == "__main__":
    main()
