"""Independently review every exclusive full hit in the repaired sharing contrast."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

import score
import wildscope_measure as measure

ROOT = score.RUN.parent
RUN = ROOT / "scoring-repair" / "scoring"
GEN = ROOT / "development-repair"
LINKS = score.SCORE / "links.remote.json"
ARMS = ("informed", "no_initial_answers")
CONTRAST = "informed_minus_no_initial_answers"


def original_votes():
    manifest = score.load(RUN / "manifest.json")
    links = RUN / "links.remote.json"
    assert manifest["links_sha256"] == score.sha(links)
    spend = score.load(links)
    votes = measure.read_votes(RUN, manifest)
    previous = measure.ORIGINAL_SCORING
    archive = measure.read_votes(previous, score.load(previous / "manifest.json"))
    for row in spend:
        for arm in row["reused_original_grades"]:
            key = row["thread"], arm
            assert key not in votes and archive[key]
            votes[key] = archive[key]
    return votes


def prepare():
    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    plan = score.load(GEN / "plan.remote.json")
    ref_source = score.load(measure.REFERENCE_PROVENANCE)
    assert plan["sample_sha256"] == ref_source["sample_sha256"] and not plan["replication_opened"]
    refs = {tuple(r["key"]): r["reference_summary"] for r in ref_source["references"]}
    rubric = load_rubric()
    votes = original_votes()
    rng = random.Random(plan["seed"] + 509)
    groups, links, packets = [], {}, {}
    for i, row in enumerate(plan["development"]):
        trace = score.load(GEN / f"thread-{i:02d}.remote.json")
        assert trace["plan_sha256"] == score.sha(GEN / "plan.remote.json")
        start = votes[i, "initial"]
        targets, misses = [], []
        for k, grade in sorted(start.items()):
            if grade in {"F", "U"}:
                continue
            pair = tuple(votes[i, arm][k] for arm in ARMS)
            if pair.count("F") == 1 and "U" not in pair:
                targets.append((k, f"{ARMS[pair.index('F')]}_exclusive"))
            elif all(g in {"A", "P"} for g in pair):
                misses.append((k, "neither_full"))
        targets.extend(rng.sample(misses, min(2, len(misses))))
        for arm in ARMS:
            cases = []
            texts = [x["text"] for x in trace["arms"][arm]["answers"]]
            rng.shuffle(texts)
            for cluster, stratum in targets:
                ref = refs[row["domain"], row["id"], cluster]
                cid = score.digest([i, arm, cluster, plan["seed"], "sharing-audit"])[:24]
                cases.append({"id": cid, "reference": ref, "requirements": {"0": ref}})
                links[cid] = {"thread": i, "arm": arm, "cluster": cluster, "stratum": stratum}
            rng.shuffle(cases)
            if cases:
                groups.append({"question": row["question"], "texts": texts, "cases": cases})
    rng.shuffle(groups)
    for i, group in enumerate(groups):
        label = f"{i:03d}"
        path = score.SCORE / "requests" / f"{label}.json"
        score.save(path, score.packet([group], rubric))
        packets[label] = {"sha256": score.sha(path), "cases": len(group["cases"])}
    score.save(LINKS, links)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": packets,
            "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS)})
    print(json.dumps({"pairs": len(links)//2, "packets": len(packets)}))


def aggregate():
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(LINKS) == manifest["links_sha256"]
    links, reviewed = score.load(LINKS), {}
    for label in manifest["packets"]:
        g = score.load(score.SCORE / "responses" / f"{label}.validated.remote.json")["grades"]
        assert not reviewed.keys() & g.keys()
        reviewed.update(g)
    assert reviewed.keys() == links.keys()
    changes = Counter()
    votes = original_votes()
    for cid, new in reviewed.items():
        row = links[cid]
        scores = votes[row["thread"], row["arm"]]
        cluster = row["cluster"]
        old = scores[cluster]
        changes[row["stratum"], row["arm"], old, new] += 1
        if old != new:
            scores[cluster] = "U"
    plan = score.load(GEN / "plan.remote.json")
    supported = measure.supported_targets()
    rows = []
    for i, thread in enumerate(plan["development"]):
        start = votes[i, "initial"]
        valid = supported[thread["domain"], thread["id"]]
        rows.append({"full_set": {CONTRAST: measure.compare_reference_subset(votes, i, start)[CONTRAST]},
                     "supported": {CONTRAST: measure.compare_reference_subset(votes, i,
                      {k: g for k, g in start.items() if k in valid})[CONTRAST]}})
    print(json.dumps({"reviewed_pairs": len(reviewed)//2,
                      "transitions": [[*k, v] for k, v in sorted(changes.items())],
                      "full_set_pp": measure.mean_comparisons(rows, "full_set")[CONTRAST],
                      "supported_pp": measure.mean_comparisons(rows, "supported")[CONTRAST],
                      "judge": score.MODEL}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
