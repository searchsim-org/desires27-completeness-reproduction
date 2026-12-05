"""Export per-question counts of stable reference matches. Raw texts stay remote."""
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCORING = ROOT / "topic-coverage-20261123-v1/scoring"


def load(path):
    return json.loads(path.read_text())


def main():
    manifest = load(SCORING / "manifest.json")
    links = load(SCORING / "links.remote.json")
    selected = {(r["fold"], r["family"], r["policy"], r["repetition"]): r["chunk_keys"]
                for r in links if r["checkpoint"] == 10 and r["policy"] in {"standpoint", "single_sequence"}}
    assert len(selected) == 40
    keys = set().union(*map(set, selected.values()))
    grades = {}
    for label, spec in manifest["packets"].items():
        if spec.get("chunk_key") not in keys:
            continue
        payload = load(SCORING / "responses" / (label + ".validated.remote.json"))["grades"]
        grades[spec["chunk_key"]] = dict(zip(spec["reference_ids"], (payload[c] for c in spec["case_ids"])))
    rows = []
    for q in range(5):
        for family in ("qwen", "mistral"):
            sets = [selected[q, family, policy, rep]
                    for policy in ("standpoint", "single_sequence") for rep in (1, 2)]
            ref = set(grades[sets[0][0]])
            assert all(grades[k].keys() == ref for items in sets for k in items)
            count = Counter()
            for unit in ref:
                decided = []
                for subset in sets:
                    labels = {grades[k][unit] for k in subset}
                    decided.append("F" if "F" in labels else "U" if "U" in labels else "A")
                a, b, c, d = decided
                if a != b or c != d or "U" in decided:
                    count["varies"] += 1
                else:
                    kind = {("F", "F"): "both", ("F", "A"): "society",
                            ("A", "F"): "single", ("A", "A"): "neither"}[a,c]
                    count[kind] += 1
            rows.append(dict(question=q+1, family=family, counts=count))
    assert sum(sum(r["counts"].values()) for r in rows) == 558
    print(json.dumps(dict(rows=rows, raw_text_exported=False)))


if __name__ == "__main__":
    main()
