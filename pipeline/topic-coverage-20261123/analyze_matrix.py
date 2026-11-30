"""Paired question differences and realized cost from the closed aggregate only."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2] / "results/topic-coverage-20261123"
METRICS = ("full_positions", "full_or_partial_positions")


def analyze(data):
    assert data["development_questions"] == 5 and not data["reserved_questions_opened"]
    cells = {(r["fold"], r["family"], r["repetition"], r["policy"], r["checkpoint"]): r
             for r in data["cells"]}
    assert len(cells) == 220 == len(data["cells"])
    costs = defaultdict(list)
    for (q, family, rep, policy, k), row in cells.items():
        costs[family, policy, k].append(row)
    expenditure = [{"family": fam, "policy": policy, "checkpoint": k,
                    **{v: mean(r[v] for r in rows) for v in ("input_tokens", "output_tokens", "calls")}}
                   for (fam, policy, k), rows in sorted(costs.items())]
    contrasts = []
    def report(label, a, b, checkpoint):
        questions = []
        for q in range(5):
            left, right = [(cells[q, fam, rep, policy, checkpoint])
                           for fam, policy in a for rep in (1, 2)], [
                          cells[q, fam, rep, policy, checkpoint] for fam, policy in b for rep in (1, 2)]
            assert len({r["reference_count"] for r in left + right}) == 1
            assert len({r["output_allowance"] for r in left + right}) == 1
            values = {m: [mean(r[m][0] for r in left) - mean(r[m][1] for r in right),
                          mean(r[m][1] for r in left) - mean(r[m][0] for r in right)] for m in METRICS}
            questions.append({"fold": q, **values})
        contrasts.append({"comparison": label, "checkpoint": checkpoint, "by_question": questions,
                          **{m: [mean(q[m][j] for q in questions) for j in (0, 1)] for m in METRICS}})

    for family in ("qwen", "mistral"):
        for k in (5, 10):
            for a, b in (("standpoint", "single_sequence"), ("named_role", "role_only"),
                         ("standpoint", "named_role")):
                report(f"{family}: {a} minus {b}", [(family, a)], [(family, b)], k)
        report(f"{family}: standpoint minus single_call", [(family, "standpoint")],
               [(family, "single_call")], 10)
        report(f"mixed role-only minus {family}", [("mixed", "role_only_mix_0"),
                                                    ("mixed", "role_only_mix_1")],
               [(family, "role_only")], 10)
    return {"contrasts_pp": contrasts, "mean_expenditure": expenditure, "judges": data["judges"],
            "questions": 5, "interval_type": "bounds from recorded unresolved matches"}


if __name__ == "__main__":
    aggregate = json.loads((ROOT / "topic-matrix-aggregate.json").read_text())
    result = analyze(aggregate)
    with (ROOT / "paired-topic-matrix.json").open("x") as stream:
        json.dump(result, stream, indent=2)
