"""Serve frozen question prompts to isolated GPT-6.2-Sol calls."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("earlier_prompt", ROOT.parent /
    "brainstorming-family-20261124-v1" / "generation.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
prior.ROOT = ROOT
prior.MODEL = "gpt-6.2-sol"
ARMS = {"single": 1, "independent": 10, "sequential": 10}
FOLDS = range(5 if ROOT.name.startswith("gpt-five-") else 2)


def freeze():
    source = prior.load(ROOT.parent / "brainstorming-family-20261124-v1" / "generation-plan.remote.json")
    assert not source["reserved_questions_opened"] and not source["reference_text_in_prompts"]
    plan = {**source, "model": prior.MODEL, "cells": source["cells"][:len(FOLDS)],
            "evaluation": "First 300 visible words; isolated model-pinned assistant calls",
            "api_key_used": False, "paid_provider_token_usage_available": False}
    assert [q["fold"] for q in plan["cells"]] == list(FOLDS)
    prior.save(ROOT / "generation-plan.remote.json", plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    if len(FOLDS) == 5:
        previous = ROOT.parent / "gpt-brainstorming-20261127-v1"
        original = prior.load(previous / "generation-plan.remote.json")
        assert original["model"] == plan["model"] and original["cells"] == plan["cells"][:2]
        files = list((previous / "generations").glob("*.json"))
        assert len(files) == 14
        for item in files:
            saved = ROOT / "generations" / item.name
            assert not saved.exists()
            shutil.copy2(item, saved)
    print(json.dumps({"model": prior.MODEL, "questions": len(FOLDS), "scored_words": 300}))


def status():
    result = []
    for q in FOLDS:
        for arm in ARMS:
            items = [prior.load(x) for x in sorted((ROOT / "generations").glob(f"{q}-{arm}-*.json"))]
            result.append({"question": q, "arm": arm, "completed": len(items),
                           "words": sum(len(x["text"].split()) for x in items)})
    print(json.dumps(result))


if __name__ == "__main__":
    op = sys.argv[1]
    if op in ("freeze", "status"):
        {"freeze": freeze, "status": status}[op]()
    else:
        q, arm, slot = int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
        assert q in FOLDS and 0 <= slot < ARMS[arm]
        {"prompt": prior.next_prompt, "ingest": prior.ingest}[op](q, arm, slot)
