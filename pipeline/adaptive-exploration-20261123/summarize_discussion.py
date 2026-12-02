"""Report paired bounds for matched-budget adaptive exploration once scoring closes."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "rq-closure-code-v1"))
from core import bounds


def load(path):
    return json.loads(path.read_text())


def check_phase(phase, audit=None):
    directory = ROOT / phase / "scoring"
    assert load(directory / "measurement-preflight.json")["passed"]
    manifest = load(directory / "manifest.json")
    assert not manifest["reserved_questions_opened"]
    all_grades = {}
    for label, packet in manifest["packets"].items():
        if label == "check":
            continue
        result = load(directory / "responses" / f"{label}.validated.remote.json")
        grades = result["grades"]
        assert grades.keys() == set(packet["case_ids"])
        all_grades[packet["pool"]] = [
            "U" if audit is not None and k in audit and audit[k] != grades[k] else grades[k]
            for k in packet["case_ids"]]
    return load(directory / "links.remote.json"), all_grades


def audit_labels():
    directory = ROOT / "society-audit-sol61" / "scoring"
    assert load(directory / "measurement-preflight.json")["passed"]
    masks = load(directory / "first-grader-masks.remote.json")
    result = {}
    for label, mask in masks.items():
        grades = load(directory / "responses" / f"{label}.validated.remote.json")["grades"]
        assert grades.keys() == mask.keys() and not result.keys() & grades.keys()
        result.update(grades)
    return result


def main(mode):
    audit = audit_labels() if mode == "society-audited" else None
    links, grades = check_phase("society", audit)
    if mode == "all":
        additional, compact_grades = check_phase("single")
        assert not grades.keys() & compact_grades.keys()
        links += additional
        grades.update(compact_grades)
    arms = {(r["fold"], r["arm"]): r for r in links}
    contrasts = {}
    for comparator in sorted({a for i, a in arms if a != "adaptive_society"}):
        rows = []
        for q in range(5):
            left, right = arms[q, "adaptive_society"], arms[q, comparator]
            groups = [[r["initial"], r["updates"]] for r in (left, right)]
            initial_left, initial_right = [[g[0]] for g in groups]
            keys = set(groups[0] + groups[1])
            length, = {len(grades[k]) for k in keys}
            ids = range(length)
            values = {}
            for threshold, valid in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
                bank = {k: ({j for j in ids if grades[k][j] in valid},
                            {j for j in ids if grades[k][j] in valid | {"U"}}) for k in keys}
                for outcome, comparator_groups, fn in (
                    ("total", groups, lambda a, b: a-b),
                    ("new", [groups[0], initial_left, groups[1], initial_right],
                     lambda a, i, b, j: (a-i)-(b-j)),
                ):
                    raw = bounds(bank, comparator_groups, ids, fn)
                    values[threshold + "_" + outcome] = [100*v/length for v in raw]
            rows.append({"fold": q, "reference_positions": length, **values})
        contrasts[comparator] = {"by_question": rows, "mean_pp": {
            key: [mean(r[key][i] for r in rows) for i in (0, 1)]
            for key in ("full_total", "full_new", "full_or_partial_total", "full_or_partial_new")}}
    result = {"questions": 5, "mode": mode, "judge": "gpt-6.1-terra",
              "decisions": dict(Counter(v for pool in grades.values() for v in pool)),
              "contrasts": contrasts, "expenditure": links, "reserved_questions_opened": False,
              "audited_cases": len(audit or {}), "judgment_disagreements_treated_as_unresolved": audit is not None}
    out = ROOT / f"adaptive-positions-{mode}-aggregate.json"
    with out.open("x") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({"mode": mode, "contrasts": len(contrasts), "decisions": result["decisions"]}))


if __name__ == "__main__":
    if sys.argv[1] not in ("society", "all", "society-audited"):
        raise ValueError("Expected society, society-audited, or all")
    main(sys.argv[1])
