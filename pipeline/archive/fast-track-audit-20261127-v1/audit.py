"""Prepare and reconcile a paired, blinded audit on the cluster."""
import argparse
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path
import random
from statistics import mean
import sys

import score

SOURCE = score.RUN.parent / "topic-coverage-20261123-v1" / "scoring"
METADATA = score.SCORE / "audit-selection.remote.json"
ARMS = ("standpoint", "single_sequence")
FAMILIES = ("qwen", "mistral")
STRATA = ("independent_only", "solo_only", "partial", "absent")
SEED = 2026112701


def bank():
    manifest = score.load(SOURCE / "manifest.json")
    links_file = SOURCE / "links.remote.json"
    assert score.sha(links_file) == manifest["links_sha256"]
    chunks = {}
    for label, meta in manifest["packets"].items():
        if label == "check":
            continue
        path = SOURCE / "requests" / (label + ".json")
        assert score.sha(path) == meta["sha256"]
        group, = score.load(path)["groups"]
        grades = score.load(SOURCE / "responses" / (label + ".validated.remote.json"))["grades"]
        assert [c["id"] for c in group["cases"]] == meta["case_ids"]
        assert grades.keys() == set(meta["case_ids"])
        chunks[meta["chunk_key"]] = (
            group, {r: grades[c] for r, c in zip(meta["reference_ids"], meta["case_ids"], strict=True)},
            dict(zip(meta["reference_ids"], group["cases"], strict=True)),
        )
    pairs = defaultdict(dict)
    for link in score.load(links_file):
        arm = link["policy"]
        if link["checkpoint"] != 10 or arm not in ARMS:
            continue
        context = link["family"], link["fold"], link["repetition"]
        groups, grades, cases = zip(*(chunks[k] for k in link["chunk_keys"]), strict=True)
        assert all(g.keys() == grades[0].keys() for g in grades)
        assert all(x.keys() == cases[0].keys() for x in cases)
        pooled = {r: next(v for v in ("F", "U", "P", "A") if any(g[r] == v for g in grades))
                  for r in grades[0]}
        texts = ["".join(ln.values()) for group in groups for ln in group["source_answers"]]
        assert len(texts) == 10
        assert len({g["question"] for g in groups}) == 1
        pairs[context][arm] = {"grades": pooled, "cases": cases[0], "texts": texts,
                               "question": groups[0]["question"]}
    assert len(pairs) == 20 and all(set(arms) == set(ARMS) for arms in pairs.values())
    return pairs


def classify(a, b):
    if "U" in (a, b) or (a, b) == ("F", "F"):
        return None
    if a == "F":
        return "independent_only"
    if b == "F":
        return "solo_only"
    return "partial" if "P" in (a, b) else "absent"


def sample(pairs, rng):
    buckets = defaultdict(list)
    for (family, fold, rep), arms in sorted(pairs.items()):
        left, right = (arms[arm]["grades"] for arm in ARMS)
        assert left.keys() == right.keys()
        for ref in sorted(left):
            stratum = classify(left[ref], right[ref])
            if stratum:
                buckets[family, fold, stratum].append((rep, ref))
    chosen, counts = defaultdict(list), []
    for family in FAMILIES:
        for stratum in STRATA:
            quota = 2 if stratum.endswith("_only") else 1
            selected = {f: min(quota, len(buckets[family, f, stratum])) for f in range(5)}
            while sum(selected.values()) < 5 * quota:
                available = [f for f in range(5) if selected[f] < len(buckets[family, f, stratum])]
                if not available:
                    break
                fold = min(available, key=lambda f: (selected[f], f))
                selected[fold] += 1
            for fold, n in selected.items():
                pool = buckets[family, fold, stratum]
                counts.append({"family": family, "fold": fold, "stratum": stratum,
                               "available": len(pool), "sampled": n})
                for rep, ref in rng.sample(pool, n):
                    chosen[family, fold, rep].append((ref, stratum))
    assert sum(map(len, chosen.values())) <= 60
    return chosen, counts


def prepare():
    assert not METADATA.exists()
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric
    rubric = load_rubric()
    assert hashlib.sha256(rubric.GRADE.encode()).hexdigest() == score.CRITERION_SHA
    rng = random.Random(SEED)
    pairs = bank()
    selected, counts = sample(pairs, rng)
    groups, metadata, packets = [], {}, {}
    # Submit one procedure per packet. Reviewers cannot see the other procedure for that item.
    for (family, fold, rep), targets in sorted(selected.items()):
        for arm in ARMS:
            info = pairs[family, fold, rep][arm]
            texts = list(info["texts"])
            rng.shuffle(texts)
            cases = []
            for ref, stratum in targets:
                case = info["cases"][ref]
                cid = score.digest([SEED, family, fold, rep, arm, ref])[:24]
                cases.append({**case, "id": cid})
                metadata[cid] = {"family": family, "fold": fold, "repetition": rep, "arm": arm,
                                 "reference_id": ref, "stratum": stratum,
                                 "first": info["grades"][ref]}
            rng.shuffle(cases)
            groups.append({"texts": texts, "question": info["question"], "cases": cases})
    rng.shuffle(groups)
    for index, group in enumerate(groups):
        label = f"{index:03d}"
        path = score.SCORE / "requests" / (label + ".json")
        score.save(path, score.packet([group], rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(group["cases"])}
    score.save(METADATA, {"cases": metadata, "sampling": counts, "seed": SEED})
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": packets,
               "code_sha256": score.sha(Path(score.__file__)), "selection_sha256": score.sha(METADATA),
               "reserved_questions_opened": False})
    print(score.json.dumps({"packets": len(packets), "paired_cases": len(metadata) // 2,
                            "by_stratum": dict(Counter(m["stratum"] for m in metadata.values()))}))


def strict(grade):
    return grade if grade in ("F", "U") else "nonfull"


def wilson(k, n):
    if not n:
        return None
    z = 1.959963984540054
    p = k / n
    divisor = 1 + z*z/n
    mid = (p + z*z/(2*n)) / divisor
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / divisor
    return max(0, mid-half), min(1, mid+half)


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(METADATA) == manifest["selection_sha256"]
    selection = score.load(METADATA)
    metadata = selection["cases"]
    grades = {}
    for label, packet in manifest["packets"].items():
        data = score.load(score.SCORE / "responses" / (label + ".validated.remote.json"))
        assert not grades.keys() & data["grades"].keys()
        assert data["cases"] == packet["cases"]
        grades.update(data["grades"])
    assert grades.keys() == metadata.keys()
    pairs = bank()
    disagreement = defaultdict(Counter)
    breakdown = defaultdict(Counter)
    for cid, row in metadata.items():
        family, fold, rep, arm, ref, stratum, first = (row[k] for k in (
            "family", "fold", "repetition", "arm", "reference_id", "stratum", "first"))
        second = grades[cid]
        assigned = pairs[family, fold, rep][arm]["grades"]
        assert assigned[ref] == first
        key = (stratum, arm)
        disagreement[key][f"{first}->{second}"] += 1
        breakdown[family, fold, stratum, arm][f"{first}->{second}"] += 1
        if strict(first) != strict(second):
            assigned[ref] = "U"
    stats = []
    for (stratum, arm), counts in sorted(disagreement.items()):
        n = sum(counts.values())
        agree = sum(v for k, v in counts.items() if strict(k[0]) == strict(k[-1]))
        stats.append({"stratum": stratum, "arm": arm, "n": n, "strict_agree": agree,
                      "wilson_95": wilson(agree, n), "transitions": dict(counts)})
    gate = {arm: (disagreement[stratum, arm]["F->F"] >= 0.8 * sum(disagreement[stratum, arm].values())
                  and sum(disagreement[stratum, arm].values()) > 0)
            for arm, stratum in zip(ARMS, STRATA[:2], strict=True)}
    result = []
    for family in FAMILIES:
        folds = []
        for fold in range(5):
            reps = []
            for rep in (1, 2):
                a, b = (pairs[family, fold, rep][arm]["grades"] for arm in ARMS)
                full_a, full_b = (sum(v == "F" for v in g.values()) for g in (a, b))
                u_a, u_b = (sum(v == "U" for v in g.values()) for g in (a, b))
                reps.append([100 * (full_a - full_b - u_b) / len(a),
                             100 * (full_a + u_a - full_b) / len(a)])
            folds.append([mean(rep[i] for rep in reps) for i in (0, 1)])
        result.append({"family": family, "fold_pp": folds,
                       "mean_pp": [mean(f[i] for f in folds) for i in (0, 1)]})
    print(score.json.dumps({"paired_cases": len(metadata) // 2, "arm_decisions": len(metadata),
          "first_judge": "gpt-6.1-terra", "second_judge": score.MODEL,
          "preflight": score.load(score.SCORE / "measurement-preflight.json"),
          "arm_gate": gate, "sampling": selection["sampling"], "natural_agreement": stats,
          "breakdown": [{"family": f, "fold": q, "stratum": s, "arm": a, "transitions": dict(c)}
                        for (f, q, s, a), c in sorted(breakdown.items())],
          "matching_sensitivity": result, "reserved_questions_opened": False}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("prepare", "aggregate"))
    {"prepare": prepare, "aggregate": aggregate}[parser.parse_args().operation]()
