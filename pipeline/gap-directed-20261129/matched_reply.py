"""Compare directed replies with archived fixed replies cut to the same allowance."""
from collections import defaultdict
import json
from pathlib import Path
import random
import sys

import score

PRIMARY = score.RUN.with_name("gap-directed-20261129-v1")
sys.path.insert(0, str(PRIMARY))
import measure
import run

LINKS = score.SCORE / "links.remote.json"


def prepare():
    from tokenizers import Tokenizer

    sys.path.insert(0, str(score.CODE))
    from audit_hosted_packets import load_rubric

    tok = Tokenizer.from_file(str(Path(run.SNAPSHOT) / "tokenizer.json"))
    rubric = load_rubric()
    plan = score.load(PRIMARY / "plan.remote.json")
    refs = defaultdict(list)
    for r in score.load(score.FRAME)["references"]:
        refs[r["fold"]].append(r)
    maps = score.load(score.MAPS)
    rng = random.Random(plan["seed"] + 421)
    entries, identical = [], []
    for c in plan["cells"]:
        q, rep = c["fold"], c["rep"]
        row = score.load(PRIMARY / f"pair-{q}-{rep}.remote.json")
        assert row["plan"] == score.sha(PRIMARY / "plan.remote.json")
        cap = row["common_output_cap"]
        original = [r["text"] for r in row["arms"]["fixed"]["outputs"]]
        texts = [tok.decode(tok.encode(t, add_special_tokens=False).ids[:cap]).strip() for t in original]
        if texts == [r["text"] for r in row["arms"]["directed"]["outputs"]]:
            identical.append([q, rep])
            continue
        cases, names = [], {}
        for r in refs[q]:
            req = maps[r["id"]]
            assert req["valid"] and not req["unresolved"]
            cid = score.digest([plan["seed"], q, rep, r["id"], "matched-reply"])[:24]
            cases.append({"id": cid, "reference": r["reference"], "requirements": {
                str(i): group["t"] for i, group in enumerate(req["map"]["required"])}})
            names[cid] = r["id"]
        rng.shuffle(texts)
        rng.shuffle(cases)
        entries.append(([q, rep], names, {"question": c["question"], "texts": texts, "cases": cases}))
    rng.shuffle(entries)
    manifest = {}
    for i, (key, names, group) in enumerate(entries):
        p = f"{i:03d}"
        path = score.SCORE / "requests" / f"{p}.json"
        score.save(path, score.packet([group], rubric))
        manifest[p] = {"sha256": score.sha(path), "cases": len(names), "aliases": names, "key": key}
    score.save(LINKS, identical)
    score.save(score.SCORE / "manifest.json", {"model": score.MODEL, "packets": manifest,
               "code_sha256": score.sha(Path(score.__file__)), "links_sha256": score.sha(LINKS)})
    print(json.dumps({"identical_pairs": len(identical), "packets": len(manifest)}))


def aggregate():
    arms, _ = measure.data(PRIMARY / "scoring")
    manifest = score.load(score.SCORE / "manifest.json")
    assert score.sha(LINKS) == manifest["links_sha256"]
    identical = score.load(LINKS)
    for q, rep in identical:
        arms[q, rep]["fixed_prefix"] = arms[q, rep]["directed"]
    for p, row in manifest["packets"].items():
        grades = score.load(score.SCORE / "responses" / f"{p}.validated.remote.json")["grades"]
        assert grades.keys() == row["aliases"].keys()
        case = arms[tuple(row["key"])]
        case["fixed_prefix"] = {row["aliases"][cid]: v for cid, v in grades.items()}
        assert case["fixed_prefix"].keys() == case["directed"].keys()
    print(json.dumps({"identical_pairs": len(identical), "prefix_sensitivity": {
        label: measure.compare(arms, "directed", "fixed_prefix", accepted)
        for label, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"}))
    }, "counterfactual_generation": False}))


if __name__ == "__main__":
    {"prepare": prepare, "aggregate": aggregate}[sys.argv[1]]()
