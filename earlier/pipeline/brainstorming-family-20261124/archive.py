"""Rescore initial and single-call generations on the identical Overton references."""
import json
import sys
from pathlib import Path
from statistics import mean
from collections import Counter

import score

ARCHIVE = score.BASE.parent / "frontier-followup-20261117"
FRAME = score.load(score.FRAME)
MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2", "deepseek-flash")


def usage(records):
    return {field: sum(r["usage"].get(field, r["usage"].get(alias, 0)) for r in records)
            for field, alias in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"))}


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    maps = score.load(score.MAPS)
    check = score.load(score.SCORE / "preflight-manifest.json")
    rows = dict(check["packets"])
    cases = [c for c in score.load(ARCHIVE / "pilot-cases.json") if c["id"].startswith("overton-")]
    assert len(cases) == 2
    conditions = []
    for c in cases:
        prefix = c["id"].removeprefix("overton-")
        refs = [r for r in FRAME["references"] if r["issue"].startswith(prefix)]
        assert refs and len({r["issue"] for r in refs}) == 1
        assert refs[0]["question"].split() == c["question"].split()
        for model in MODELS:
            data = score.load(ARCHIVE / "generations" / f'{c["id"]}-{model}.json')
            assert data["generation_references_visible"] is False and len(data["sets"]["initial"]) == 10
            for arm, records in (("independent", data["sets"]["initial"]), ("single_call", [data["finals"]["single"]])):
                ids = []
                for r in refs:
                    m = maps[r["id"]]
                    assert m["valid"] and not m["unresolved"]
                    ids.append({"id": score.digest([c["id"], model, arm, r["id"]])[:24],
                                "reference": r["reference"], "requirements": {
                                    str(i): v["t"] for i, v in enumerate(m["map"]["required"])}})
                conditions.append((c, refs, model, arm, records, ids))

    import random
    random.Random(20261124).shuffle(conditions)
    for n, (c, refs, model, arm, records, ids) in enumerate(conditions):
        label = f"{n:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        if len(sys.argv) > 2:
            from visible_budget import prefix
            texts, seen = prefix(records, int(sys.argv[2]))
            assert seen == int(sys.argv[2]), (model, arm, seen)
        else:
            texts = [r["text"] for r in records]
        score.save(path, score.packet([{"texts": texts, "cases": ids, "question": c["question"]}], rubric))
        rows[label] = {"sha256": score.sha(path), "fold": refs[0]["fold"], "model": model, "arm": arm,
                       "case_ids": [r["id"] for r in ids], "tokens": usage(records)}
    score.save(score.SCORE / "manifest.json", {"packets": rows, "model": score.MODEL,
               "code_sha256": score.sha(Path(score.__file__)), "reserved_questions_opened": False,
               "visible_word_checkpoint": int(sys.argv[2]) if len(sys.argv) > 2 else None})
    print(json.dumps({"packets": len(conditions), "models": len(MODELS), "matched_questions": len(cases)}))


def aggregate():
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    rows = []
    manifest = score.load(score.SCORE / "manifest.json")
    for lab, meta in manifest["packets"].items():
        if lab == "check":
            continue
        a = score.load(score.SCORE / "responses" / f"{lab}.validated.remote.json")["grades"]
        assert a.keys() == set(meta["case_ids"])
        n = len(a)
        bins = Counter(a.values())
        rows.append({k: meta[k] for k in ("fold", "model", "arm", "tokens")} | {
            "reference_count": n, "counts": dict(bins),
            "full": [100 * bins["F"]/n, 100*(bins["F"]+bins["U"])/n],
            "full_or_partial": [100*(bins["F"]+bins["P"])/n, 100*(n-bins["A"])/n]})
    out = {}
    for model in MODELS:
        grouped = {arm: [r for r in rows if (r["model"], r["arm"]) == (model, arm)]
                   for arm in ("independent", "single_call")}
        assert all(len(r) == 2 for r in grouped.values())
        out[model] = {arm: {m: [mean(r[m][i] for r in rs) for i in (0, 1)]
                            for m in ("full", "full_or_partial")} |
                      {"input": mean(r["tokens"]["input_tokens"] for r in rs),
                       "output_includes_reasoning": mean(r["tokens"]["output_tokens"] for r in rs)}
                      for arm, rs in grouped.items()}
    score.save(score.RUN / "frontier-brainstorming-aggregate.json", {
        "rows": rows, "summary": out, "question_folds": sorted({r["fold"] for r in rows}),
        "judge": score.MODEL, "visible_word_checkpoint": manifest.get("visible_word_checkpoint"),
        "reserved_questions_opened": False})
    print(json.dumps({"models": len(out), "conditions": len(rows)}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
