"""Sample blinded natural cases for an independent subscription judge."""
import json
from statistics import mean
import sys

import score

OUT = score.RUN
FIRST = OUT.parent / "society" / "scoring"


def prepare():
    manifest = score.load(FIRST / "manifest.json")
    links = score.load(FIRST / "links.remote.json")
    by_pool = {v["pool"]: key for key, v in manifest["packets"].items() if key != "check"}
    out = dict(score.load(score.SCORE / "preflight-manifest.json")["packets"])
    original = {}
    for fold in range(5):
        assigned = {r["arm"]: r for r in links if r["fold"] == fold}
        groups = []
        selected = {}
        for arm, link in sorted(assigned.items()):
            tag = by_pool[link["updates"]]
            grade = score.load(FIRST / "responses" / f"{tag}.validated.remote.json")["grades"]
            packet = score.load(FIRST / "requests" / f"{tag}.json")
            other_arm, = set(assigned) - {arm}
            other_tag = by_pool[assigned[other_arm]["updates"]]
            other = score.load(FIRST / "responses" / f"{other_tag}.validated.remote.json")["grades"]
            possibilities = list(grade.values())
            competing = list(other.values())
            assert len(possibilities) == len(competing)
            ranked = sorted(range(len(possibilities)), key=lambda i: (
                not ("F" in (possibilities[i], competing[i]) and possibilities[i] != competing[i]),
                score.digest([fold, i]),
            ))[:6]
            group, = packet["groups"]
            cases = []
            for i in ranked:
                case = group["cases"][i]
                cid = case["id"]
                if cid not in selected:
                    selected[cid] = grade[cid]
                    cases.append(case)
            if cases:
                groups.append({**group, "cases": cases})
        assert groups
        label = f"{fold:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        score.save(path, {**packet, "groups": groups})
        out[label] = {"sha256": score.sha(path), "cases": len(selected)}
        original[label] = selected
    score.save(score.SCORE / "first-grader-masks.remote.json", original)
    score.save(score.SCORE / "manifest.json", {"packets": out, "model": score.MODEL,
               "code_sha256": score.sha(score.RUN / "score.py"), "reserved_questions_opened": False})
    print(json.dumps({"packets": len(original), "cases": sum(map(len, original.values()))}))


def aggregate():
    masks = score.load(score.SCORE / "first-grader-masks.remote.json")
    pairs = []
    for label, mask in sorted(masks.items()):
        grades = score.load(score.SCORE / "responses" / f"{label}.validated.remote.json")["grades"]
        assert grades.keys() == mask.keys()
        pairs.extend((mask[k], grades[k]) for k in mask)
    positives = [(a, b) for a, b in pairs if a == "F"]
    non_full = [(a, b) for a, b in pairs if a in ("P", "A")]
    n = len(pairs)
    result = {"cases": n, "exact": sum(a == b for a, b in pairs),
              "agree_full": sum(a == b for a,b in positives), "original_full": len(positives),
              "agree_non_full": sum(b in ("P", "A") for a,b in non_full),
              "original_non_full": len(non_full), "unresolved_second_judge": sum(b == "U" for a,b in pairs),
              "judges": ["gpt-6.1-terra", score.MODEL], "reserved_questions_opened": False}
    score.save(OUT / "adaptive-natural-judge-audit.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
