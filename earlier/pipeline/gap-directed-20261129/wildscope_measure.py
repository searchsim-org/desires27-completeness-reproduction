"""Score cumulative discovery on the external development threads."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import re
from statistics import mean
import sys

import score

REPAIR = score.RUN.name == "scoring-repair"
GEN = score.RUN.parent / ("development-repair" if REPAIR else "development")
ORIGINAL_GEN = score.RUN.parent / "development"
ORIGINAL_SCORING = score.RUN.parent / "scoring-run" / "scoring"
PLAN = GEN / "plan.remote.json"
REFERENCE_PROVENANCE = score.RUN.parent / "development-reference-provenance.remote.json"
LINKS = score.SCORE / "links.remote.json"
REFERENCE_REVIEW = score.RUN.parent / "reference-audit" / "scoring"
REFERENCE_REVIEW_SEED = 2026112917
ARMS = ("initial", "informed", "no_initial_answers", "fixed", "solo")
COMPARISONS = (("informed", "no_initial_answers"), ("informed", "fixed"), ("informed", "solo"))


def solo_parts(text):
    starts = list(re.finditer(r"(?m)^\s*(?:\*\*)?([1-5])[.)][ \t]", text))
    if len(starts) < 2 or [int(m.group(1)) for m in starts] != list(range(1, len(starts)+1)):
        return [text]
    return [text[m.start():starts[i+1].start() if i + 1 < len(starts) else len(text)].strip()
            for i, m in enumerate(starts)]


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    rubric = load_rubric()
    plan, ref_data = score.load(PLAN), score.load(REFERENCE_PROVENANCE)
    assert plan["sample_sha256"] == ref_data["sample_sha256"] and not plan["replication_opened"]
    references = defaultdict(list)
    for r in ref_data["references"]:
        domain, thread, key = r["key"]
        references[domain, thread].append((key, r["reference_summary"]))
    order, spend, packets = [], [], {}
    rng = random.Random(plan["seed"])
    for i, thread in enumerate(plan["development"]):
        trace = score.load(GEN / f"thread-{i:02d}.remote.json")
        assert trace["plan_sha256"] == score.sha(PLAN) and not trace["replication_opened"]
        refs = references[thread["domain"], thread["id"]]
        assert refs and len(refs) == len({r[0] for r in refs})
        texts = {"initial": [r["text"] for r in trace["initials"]]}
        for arm, rec in trace["arms"].items():
            texts[arm] = [r["text"] for r in rec["answers"]]
        texts["solo"] = solo_parts(texts["solo"][0])
        reused = []
        if REPAIR:
            original = score.load(ORIGINAL_GEN / f"thread-{i:02d}.remote.json")
            assert original["plan_sha256"] == plan["original_plan_sha256"]
            assert trace["initials"] == original["initials"]
            reused = ["initial"]
            reused.extend(a for a in trace["arms"] if
                          [r["text"] for r in trace["arms"][a]["answers"]] ==
                          [r["text"] for r in original["arms"][a]["answers"]])
            assert "fixed" in reused
        spend.append({"thread": i, "domain": thread["domain"], "budget": trace["ceiling"],
                      "spent": {a: r["tokens"] for a, r in trace["arms"].items()},
                      "solo_blocks": len(texts["solo"]), "reused_original_grades": reused,
                      "probe_status": {
                          a: r["probe_status"] for a, r in trace["arms"].items() if "probe_status" in r}})
        for arm in ARMS:
            if arm in reused:
                continue
            rng.shuffle(texts[arm])
            cases, aliases = [], {}
            for key, summary in refs:
                cid = score.digest([plan["seed"], i, arm, key])[:24]
                aliases[cid] = key
                cases.append({"id": cid, "reference": summary, "requirements": {"0": summary}})
            rng.shuffle(cases)
            for offset in range(0, len(cases), 30):
                chunk = cases[offset:offset+30]
                order.append((i, arm, {c["id"]: aliases[c["id"]] for c in chunk},
                              {"question": thread["question"], "texts": texts[arm], "cases": chunk}))
    rng.shuffle(order)
    for i, (thread, arm, aliases, group) in enumerate(order):
        name = f"{i:03d}"
        path = score.SCORE / "requests" / f"{name}.json"
        score.save(path, score.packet([group], rubric))
        packets[name] = {"sha256": score.sha(path), "cases": len(aliases),
                         "thread": thread, "arm": arm, "aliases": aliases}
    score.save(LINKS, spend)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL,
        "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS),
        "replication_opened": False, "packets": packets})
    print(json.dumps({"development_threads": len(spend), "packets": len(packets),
                      "references": sum(len(g) for g in references.values())}))


def possible(grade, accepted):
    if grade == "U":
        return (0, 1)
    return (int(grade in accepted),)


def compare_reference_subset(votes, thread, start):
    comparisons = {}
    for left, right in COMPARISONS:
        metrics = {}
        for metric, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
            intervals = [[(l - r) * (1 - s) for l in possible(votes[thread, left][k], accepted)
                          for r in possible(votes[thread, right][k], accepted)
                          for s in possible(g, accepted)] for k, g in start.items()]
            metrics[metric] = [100 * mean(fn(v) for v in intervals) for fn in (min, max)]
        comparisons[f"{left}_minus_{right}"] = metrics
    return comparisons


def supported_targets():
    manifest = score.load(REFERENCE_REVIEW / "manifest.json")
    verdicts = {}
    for label in manifest["packets"]:
        path = REFERENCE_REVIEW / "responses" / f"{label}.validated.remote.json"
        grades = score.load(path)["grades"]
        assert not verdicts.keys() & grades.keys()
        verdicts.update(grades)
    targets = defaultdict(set)
    for row in score.load(REFERENCE_PROVENANCE)["references"]:
        domain, thread, cluster = row["key"]
        cid = score.digest([REFERENCE_REVIEW_SEED, domain, thread, cluster])[:24]
        if verdicts[cid] == "F":
            targets[domain, thread].add(cluster)
    return targets


def mean_comparisons(rows, key):
    columns = rows[0][key]
    return {label: {metric: [mean(row[key][label][metric][i] for row in rows) for i in (0, 1)]
                    for metric in metrics}
            for label, metrics in columns.items()}


def read_votes(root, manifest):
    votes = defaultdict(dict)
    for p, spec in manifest["packets"].items():
        g = score.load(root / "responses" / f"{p}.validated.remote.json")["grades"]
        assert g.keys() == spec["aliases"].keys()
        key = spec["thread"], spec["arm"]
        incoming = {spec["aliases"][cid]: vote for cid, vote in g.items()}
        assert not votes[key].keys() & incoming.keys()
        votes[key].update(incoming)
    return votes


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert manifest["links_sha256"] == score.sha(LINKS) and not manifest["replication_opened"]
    spend = score.load(LINKS)
    plan = score.load(PLAN)["development"]
    supported = supported_targets()
    votes = read_votes(score.SCORE, manifest)
    if REPAIR:
        original = score.load(ORIGINAL_SCORING / "manifest.json")
        assert original["model"] == manifest["model"] and not original["replication_opened"]
        archived = read_votes(ORIGINAL_SCORING, original)
        for row in spend:
            for arm in row["reused_original_grades"]:
                key = row["thread"], arm
                assert key not in votes and archived[key]
                votes[key] = archived[key]
    rows, counts = [], Counter()
    for trace in spend:
        i = trace["thread"]
        start = votes[i, "initial"]
        assert start and all(start.keys() == votes[i, a].keys() for a in ARMS)
        for a in ARMS:
            counts.update(votes[i, a].values())
        retained = supported[trace["domain"], plan[i]["id"]]
        supported_start = {cluster: grade for cluster, grade in start.items() if cluster in retained}
        assert supported_start, f"No sampled source witness for thread index {i}"
        rows.append({"thread": i, "domain": trace["domain"], "references": len(start),
                     "supported_references": len(supported_start),
                     "comparisons": compare_reference_subset(votes, i, start),
                     "reference_supported_comparisons": compare_reference_subset(votes, i, supported_start)})
    print(json.dumps({"questions": len(rows), "development_only": True,
        "screened_for_replication": False, "by_question": rows, "judgments": counts, "spend": spend,
        "mean_pp": mean_comparisons(rows, "comparisons"),
        "reference_supported_mean_pp": mean_comparisons(rows, "reference_supported_comparisons")}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
