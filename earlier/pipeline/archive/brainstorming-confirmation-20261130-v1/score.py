"""Freeze, validate and aggregate blinded full-position grades on the cluster."""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
import sqlite3
from statistics import mean
import sys

BASE = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
RUN = Path(__file__).resolve().parent
CODE = BASE / "parallel-rq-closure-code-v1"
SCORE = RUN / "scoring"
CRITERION_SHA = "00b8a94cac171491a2e77745bfe061da53fc21871a6246497fb8bd62429ff794"
FRAME = BASE / "graded-matching-v1/plan.remote.json"
MAPS = BASE / "graded-matching-v1/literal-completion-v1/positive-class-audit-v1/maps.remote.json"
MODEL = "gpt-6.1-sol"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def save(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, indent=2)


def indexed_sources(sources):
    result, owners = [], []
    for t in sources:
        lines = t.splitlines(keepends=True) or [""]
        a = len(owners)
        result.append({str(a + i): line for i, line in enumerate(lines)})
        owners.extend([len(result) - 1] * len(lines))
    return result, owners


def packet(items, rubric):
    rows = []
    for group in items:
        blocks, _ = indexed_sources(group["texts"])
        rows.append({"question": group["question"], "source_answers": blocks,
                     "cases": group["cases"]})
    instructions = (
        _prompt('brainstorming-confirmation-20261130-v1', 'score.58.8')
    )
    return {"criterion": rubric.GRADE, "instructions": instructions, "groups": rows}


def prepare_controls():
    sys.path.insert(0, str(CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    assert sha256(rubric.GRADE.encode()).hexdigest() == CRITERION_SHA
    groups, controls = [], {}
    for c in load(FRAME)["controls"]:
        cid = digest(["archived-control", c["id"]])[:24]
        controls[cid] = {"expected": c["expected"], "kind": "archived"}
        groups.append({"texts": [c["source"]], "question": c["question"],
                       "cases": [{"id": cid, "reference": c["reference"],
                                  "requirements": {"0": c["reference"]}}]})
    assert len(controls) == 21
    target = "Support a basic income only if the existing disability benefits remain in place."
    question = "Should a basic income be adopted?"
    for name, expected, texts in [
        ("no-stitching", "P", ["I support adopting a basic income.",
                              "Existing disability benefits should remain in place."]),
        ("one-complete-witness", "F", ["We should reject basic income.",
                                      "Support a basic income only if existing disability benefits stay in place."]),
    ]:
        cid = digest(["pool-control", name])[:24]
        controls[cid] = {"expected": expected, "kind": "pool"}
        groups.append({"texts": texts, "question": question,
                       "cases": [{"id": cid, "reference": target,
                                  "requirements": {"0": target}}]})
    random.Random(20261122).shuffle(groups)
    assert not (SCORE / "preflight-manifest.json").exists()
    (SCORE / "requests").mkdir(parents=True, exist_ok=True)
    (SCORE / "responses").mkdir(exist_ok=True)
    p = SCORE / "requests/check.json"
    save(p, packet(groups, rubric))
    save(SCORE / "controls.remote.json", controls)
    save(SCORE / "preflight-manifest.json",
         {"model": MODEL, "code_sha256": sha(Path(__file__)),
          "packets": {"check": {"sha256": sha(p), "cases": len(controls)}},
          "controls_sha256": sha(SCORE / "controls.remote.json")})
    print(json.dumps({"synthetic_cases": len(controls), "model": MODEL}))


def prepare():
    assert os.environ.get("SLURM_JOB_ID")
    receipt = load(RUN / "synthesis-receipt.json")
    dbpath = RUN / "direct-endpoints.remote.sqlite"
    assert receipt["complete"] and sha(dbpath) == receipt["database_sha256"]
    sys.path.insert(0, str(CODE))
    from confirm_explicit_prepare import checked_plan, initial_bank
    from audit_hosted_packets import load_rubric

    plan = checked_plan()
    initial = initial_bank(plan)
    rubric = load_rubric()
    assert sha256(rubric.GRADE.encode()).hexdigest() == CRITERION_SHA
    frame, maps = load(FRAME), load(MAPS)
    db = sqlite3.connect("file:" + str(dbpath) + "?mode=ro", uri=True)
    ends = [json.loads(v) for (v,) in db.execute('select payload from endpoints order by key')]
    db.close()
    assert len(ends) == 30
    refs = {q: sorted((r for r in frame["references"] if r["issue"] == q),
                      key=lambda r: r["reference_id"]) for q in plan["allowed_issues"]}
    assert sorted(map(len, refs.values())) == [45, 47, 57, 62, 68] and set(refs) == {e["issue"] for e in ends}

    endpoints, natural, links, resources = {}, [], [], []
    for e in ends:
        q, rep = e["issue"], e["repetition"]
        members = [initial[q, rep, c] for c in e["initial_members"]]
        resources.append({"fold": e["fold"], "repetition": rep, "selector": e["selector"],
                          "deployment_tokens": e["input_tokens"] + e["output_tokens"] +
                          sum(r["input_tokens"] + r["output_tokens"] for r in members),
                          "final_tokens": e["output_tokens"], "final_at_cap": e["at_cap"]})
        for stage, texts in (("initial", [r["text"] for r in members]), ("direct", [e["text"]])):
            source = digest([q, stage, texts])
            if source not in endpoints:
                cases = []
                for r in refs[q]:
                    m = maps[r["id"]]
                    assert m["valid"] and not m["unresolved"]
                    cid = digest([source, r["id"]])[:24]
                    cases.append({"id": cid, "reference": r["reference"],
                                  "requirements": {str(i): v["t"] for i, v in
                                                   enumerate(m["map"]["required"])}})
                endpoints[source] = cases
                # Keep frames intact. The masked controls below check the new grouping transport.
                natural.append([{"texts": texts, "cases": cases, "question": refs[q][0]["question"]}])
            for r, case in zip(refs[q], endpoints[source]):
                links.append({"case_id": case["id"], "fold": e["fold"], "repetition": rep,
                              "selector": e["selector"], "stage": stage,
                              "reference_id": r["reference_id"]})
    assert len(links) == 3348
    assert len({(r["fold"], r["repetition"], r["selector"], r["stage"], r["reference_id"])
                for r in links}) == 3348

    random.Random(20261122).shuffle(natural)
    _, controls_manifest = get_packet("check")
    entries = dict(controls_manifest["packets"])
    for index, groups in enumerate(natural):
        label = f"{index:03d}"
        p = SCORE / "requests" / (label + ".json")
        save(p, packet(groups, rubric))
        entries[label] = {"sha256": sha(p), "cases": sum(len(g["cases"]) for g in groups)}
    save(SCORE / "links.remote.json", links)
    save(SCORE / "resources.json", resources)
    save(SCORE / "manifest.json", {"model": MODEL, "packets": entries, "logical_natural_pairs": len(links),
                                    "criterion_sha256": CRITERION_SHA, "code_sha256": sha(Path(__file__)),
                                    "links_sha256": sha(SCORE / "links.remote.json"),
                                    "requested_independent_annotators": 0,
                                    "confirmed_measurement_validity": False,
                                    "stop_gate": {"min_archived_exact": 18, "max_false_full": 0,
                                                  "pool_controls_all_exact": True}})
    print(json.dumps({"status": "ready for synthetic preflight", "natural_packets": len(natural),
                      "logical_natural_pairs": len(links)}))


def get_packet(label):
    assert re.fullmatch(r"check|[0-9]{3}", label)
    m = load(SCORE / ("preflight-manifest.json" if label == "check" else "manifest.json"))
    p = SCORE / "requests" / (label + ".json")
    assert m["code_sha256"] == sha(Path(__file__)) and sha(p) == m["packets"][label]["sha256"]
    return load(p), m


def check_grade(rubric, row, n, source):
    if row.get("v") in {"F", "P"}:
        span = row.get("w")
        if not isinstance(span, list) or len(span) != 2 or any(type(i) is not int for i in span):
            return "U", False
        a, b = span
        matches = [blocks for blocks in source if a <= b and str(a) in blocks and str(b) in blocks]
        if len(matches) != 1:
            return "U", False
        blocks = matches[0]
        start = min(map(int, blocks))
        row = {**row, "w": [a - start, b - start]}
        own_source = "".join(blocks.values())
    else:
        own_source = ""
    v = rubric.grade_result(json.dumps(row), own_source, n)
    if not v["valid"]:
        return "U", False
    return v["grade"], True


def ingest(label):
    sys.path.insert(0, str(CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    p, m = get_packet(label)
    if label != "check":
        assert load(SCORE / "measurement-preflight.json")["passed"]
    obj = json.load(sys.stdin)
    assert obj["model"] == m["model"] and isinstance(obj["output"], str)
    assert obj["packet_sha256"] == m["packets"][label]["sha256"]
    assert obj["wire_sha256"] == sha256((json.dumps(p, ensure_ascii=False) + "\n").encode()).hexdigest()
    save(SCORE / "responses" / (label + ".first.remote.json"), obj)
    try:
        rows = rubric.obj(obj["output"]).get("cases", [])
        if not isinstance(rows, list):
            rows = []
    except (ValueError, TypeError):
        rows = []
    by_id = defaultdict(list)
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            by_id[r["id"]].append(r)
    expected = {c["id"]: (len(c["requirements"]), g["source_answers"])
                for g in p["groups"] for c in g["cases"]}
    parsed = {cid: check_grade(rubric, by_id[cid][0], n, source)
              if len(by_id[cid]) == 1 else ("U", False)
              for cid, (n, source) in expected.items()}
    grade = {cid: v for cid, (v, _) in parsed.items()}
    status = {"cases": len(grade), "valid": sum(ok for _, ok in parsed.values()),
              "unresolved": sum(v == "U" for v in grade.values()),
              "extra_ids": len(set(by_id) - set(expected))}
    save(SCORE / "responses" / (label + ".validated.remote.json"), {"grades": grade, **status})
    if label == "check":
        assert m["controls_sha256"] == sha(SCORE / "controls.remote.json")
        control = load(SCORE / "controls.remote.json")
        exact = {k: sum(grade[i] == c["expected"] for i, c in control.items() if c["kind"] == k)
                 for k in ("archived", "pool")}
        false_full = sum(grade[i] == "F" and c["expected"] != "F" for i, c in control.items())
        status.update(exact=exact, false_full=false_full,
                      passed=exact["archived"] >= 18 and exact["pool"] == 2 and false_full == 0)
        save(SCORE / "measurement-preflight.json", status)
    print(json.dumps(status))


def compare(grades, terms, metric):
    coefficients = Counter()
    for key, weight in terms:
        coefficients[key] += weight
    hits = {"F"} if metric == "full" else {"F", "P"}
    lo = hi = 0
    for cid, weight in coefficients.items():
        if grades[cid] == "U":
            lo += min(0, weight)
            hi += max(0, weight)
        elif grades[cid] in hits:
            lo += weight
            hi += weight
    return lo, hi


def aggregate():
    m = load(SCORE / "manifest.json")
    assert load(SCORE / "measurement-preflight.json")["passed"]
    grades, invalid = {}, 0
    for label in sorted(m["packets"]):
        if label != "check":
            row = load(SCORE / "responses" / (label + ".validated.remote.json"))
            assert not (set(grades) & row["grades"].keys())
            grades.update(row["grades"])
            invalid += row["cases"] - row["valid"]
    p = SCORE / "links.remote.json"
    assert sha(p) == m["links_sha256"]
    links = load(p)
    by = {(l["fold"], l["repetition"], l["selector"], l["stage"], l["reference_id"]): l["case_id"]
          for l in links}
    assert len(by) == len(links) == 3348 and set(grades) == set(by.values())
    results = []
    for stage in ("initial", "direct"):
        for comparator in ("top_individual", "random"):
            for metric in ("full", "substantive"):
                question_rows, terms_by_fold = [], []
                for fold in range(5):
                    ids = sorted({l["reference_id"] for l in links if l["fold"] == fold})
                    terms = [(by[fold, rep, selector, stage, r], sign / (2 * len(ids)))
                             for rep in (1, 2) for selector, sign in
                             [("complementary", 1), (comparator, -1)] for r in ids]
                    terms_by_fold.append(terms)
                    lo, hi = compare(grades, terms, metric)
                    question_rows.append({"fold": fold, "lower_pp": 100*lo, "upper_pp": 100*hi})
                lo, hi = compare(grades, [(c, w/5) for q in terms_by_fold for c, w in q], metric)
                loo = []
                for omit in range(5):
                    a, b = compare(grades, [(c, w/4) for i, q in enumerate(terms_by_fold) if i != omit
                                             for c, w in q], metric)
                    loo.append({"excluded_fold": omit, "lower_pp": 100*a, "upper_pp": 100*b})
                results.append({"stage": stage, "comparator": comparator, "metric": metric,
                                "lower_pp": 100*lo, "upper_pp": 100*hi,
                                "by_question": question_rows, "leave_one_question_out": loo})
    resources = load(SCORE / "resources.json")
    costs = {s: {metric: mean(r[metric] for r in resources if r["selector"] == s)
                  for metric in ("deployment_tokens", "final_tokens")} for s in
             ("complementary", "top_individual", "random")}
    report = {"contrasts": results, "mean_expenditure": costs,
              "unique_natural_grades": dict(Counter(grades.values())),
              "invalid_or_missing_records_stored_unresolved": invalid,
              "synthetic_preflight": load(SCORE / "measurement-preflight.json"),
              "judge": m["model"], "judges": 1, "human_labels": 0, "references": 279,
              "folds": 5, "repetitions": 2, "raw_processing_remote": True,
              "reserved_questions_opened": False}
    save(RUN / "membership-direct-aggregate.json", report)
    print(json.dumps({"status": "complete", "contrasts": len(results), "unique_natural_cases": len(grades)}))


def status():
    preflight = SCORE / "measurement-preflight.json"
    manifest = SCORE / "manifest.json"
    responses = SCORE / "responses"
    print(json.dumps({
        "ready": manifest.exists(),
        "preflight": load(preflight) if preflight.exists() else None,
        "first": sorted(p.name.split(".")[0] for p in responses.glob("*.first.remote.json")),
        "validated": sorted(p.name.split(".")[0] for p in responses.glob("*.validated.remote.json")),
        "complete": (RUN / "membership-direct-aggregate.json").exists()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["prepare-controls", "prepare", "read", "ingest",
                                               "aggregate", "manifest", "status"])
    parser.add_argument("label", nargs="?")
    args = parser.parse_args()
    if args.operation == "prepare-controls":
        prepare_controls()
    elif args.operation == "prepare":
        prepare()
    elif args.operation == "aggregate":
        aggregate()
    elif args.operation == "manifest":
        print((SCORE / "manifest.json").read_text())
    elif args.operation == "status":
        status()
    elif args.operation == "read":
        p, _ = get_packet(args.label)
        if args.label != "check":
            assert load(SCORE / "measurement-preflight.json")["passed"]
        assert not (SCORE / "responses" / (args.label + ".first.remote.json")).exists()
        print(json.dumps(p, ensure_ascii=False))
    else:
        ingest(args.label)
