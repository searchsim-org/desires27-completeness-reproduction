"""Rejudge a frozen stratified set with the independent subscription scorer."""
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import score

PRIMARY = score.RUN.with_name(score.RUN.name.replace("-audit-", "-"))
FACTORIAL = "compact-factorial" in score.RUN.name
KEYS = score.SCORE / "primary-labels.remote.json"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


if FACTORIAL:
    root = PRIMARY.with_name("targeted-exchange-compact-random-20261127-v1")
    comparison = module("compact_membership", root / "compact_membership.py")
    selected, random_roster, plan = comparison.methods()
    frozen = root / "combined-plan.remote.json"
    assert selected.score.load(frozen) == plan
    primary = SimpleNamespace(
        ARMS=(*selected.ARMS, *random_roster.ARMS), PLAN=frozen,
        identity=selected.identity, archive=selected.archive,
        evidence=lambda cell, arm: (selected if arm in selected.ARMS else random_roster).evidence(cell, arm),
        banks=lambda: comparison.merge(selected, random_roster),
        summarize=lambda banks: comparison.summarize(selected, random_roster, banks))
else:
    sys.path.insert(0, str(PRIMARY))
    primary_score = module("primary_score", PRIMARY / "score.py")
    primary = module("primary_measure", PRIMARY / "measure.py")
    primary.score = primary_score
    primary.PRIVATE = primary_score.SCORE / "common-and-baseline.remote.json"


def sample(row, rng):
    if "compact" in PRIMARY.name:
        return sample_compact(row, rng)
    result = {"exchange": [], "control": [], "none": []}
    arms = {k: v["grades"] for k, v in row["arms"].items()}
    for idx, original in enumerate(row["start"]):
        if original == "F":
            continue
        found = {name for name, g in arms.items() if g[idx] == "F"}
        if not found:
            result["none"].append(idx)
        elif "selected_exchange" in found and ({"ten_independent", "selected_private"} - found):
            result["exchange"].append(idx)
        elif "selected_exchange" not in found and found & {"ten_independent", "selected_private"}:
            result["control"].append(idx)
    return [(label, rng.choice(items)) for label, items in result.items() if items]


def sample_compact(row, rng):
    arms = {k: v["grades"] for k, v in row["arms"].items()}
    eligible = [i for i, original in enumerate(row["start"]) if original != "F"]
    pairs = (("random_exchange", "random_private"),
             ("random_exchange", "ten_independent"),
             ("selected_exchange", "random_exchange"),
             ("selected_private", "random_private")) if FACTORIAL else (
             ("selected_exchange", "ten_independent"),
             ("selected_private", "ten_independent"),
             ("selected_exchange", "selected_private"))
    chosen = {}
    for left, right in pairs:
        for supported, other in ((left, right), (right, left)):
            options = [i for i in eligible if arms[supported][i] == "F" and arms[other][i] != "F"]
            if options:
                i = rng.choice(options)
                chosen.setdefault(i, f"{supported}>{other}")
    options = [i for i in eligible if all(values[i] != "F" for values in arms.values())]
    if options:
        chosen[rng.choice(options)] = "none"
    return [(label, i) for i, label in chosen.items()]


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    rows = primary.banks()
    plan = score.load(primary.PLAN)
    maps = score.load(score.MAPS)
    refs = defaultdict(list)
    for r in score.load(score.FRAME)["references"]:
        refs[r["issue"]].append(r)
    rng = random.Random(plan["seed"] + 1337)
    groups, originals = [], {}
    strata = Counter()
    for cell in plan["cells"]:
        key = primary.identity(cell)
        r = rows[key]
        chosen = sample(r, rng)
        strata.update(name for name, _ in chosen)
        reference = refs[cell["issue"]]
        if not chosen:
            continue
        bank = primary.archive(cell["fold"], cell["rep"])
        texts = {"start": [x["text"] for x in bank[:5]],
                 "ten_independent": [x["text"] for x in bank[5:]]}
        texts.update({arm: [x["text"] for x in primary.evidence(cell, arm)] for arm in primary.ARMS})
        first = {"start": r["start"], **{arm: result["grades"] for arm, result in r["arms"].items()}}
        for arm, sources in texts.items():
            cases = []
            for stratum, index in chosen:
                ref = reference[index]
                cid = score.digest(["audit", key, arm, index])[:24]
                originals[cid] = {"key": key, "arm": arm, "index": index, "stratum": stratum,
                                  "first": first[arm][index]}
                cases.append({"id": cid, "reference": ref["reference"], "requirements": {
                    str(i): req["t"] for i, req in enumerate(maps[ref["id"]]["map"]["required"])}})
            rng.shuffle(cases)
            groups.append({"texts": sources, "cases": cases, "question": cell["question"]})
    rng.shuffle(groups)
    manifest = {}
    for i, group in enumerate(groups):
        label = f"{i:03d}"
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([group], rubric))
        manifest[label] = {"sha256":score.sha(path), "cases":len(group["cases"]),
                           "case_ids":[c["id"] for c in group["cases"]]}
    score.save(KEYS, {"cases":originals, "strata":dict(strata)})
    score.save(score.SCORE / "manifest.json", {"packets":manifest, "model":score.MODEL,
                   "code_sha256":score.sha(Path(score.__file__)), "audit_spec_sha256":score.sha(KEYS),
                   "reserved_questions_opened":False})
    print(json.dumps({"packets":len(manifest), "arm_decisions":len(originals), "strata":dict(strata)}))


def aggregate():
    assert score.load(score.SCORE / "measurement-preflight.json")["passed"]
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(KEYS) == manifest["audit_spec_sha256"]
    original = score.load(KEYS)
    banks = primary.banks()
    transitions = Counter()
    for label, packet in manifest["packets"].items():
        votes = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert votes.keys() == set(packet["case_ids"])
        for cid, second in votes.items():
            item = original["cases"][cid]
            record = banks[item["key"]]
            arm, before = item["arm"], item["first"]
            grades = record["start"] if arm == "start" else record["arms"][arm]["grades"]
            assert grades[item["index"]] == before
            transitions[f"{before}->{second}"] += 1
            if before != second:
                grades[item["index"]] = "U"
    result = primary.summarize(banks)
    result.update(audit_judge=score.MODEL, audit_transitions=dict(transitions),
                  audit_transitions_n=sum(transitions.values()), audit_strata=original["strata"])
    print(json.dumps(result))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
