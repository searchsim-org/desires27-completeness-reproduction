"""Serve two frozen question prompts to isolated GPT-6.2-Sol calls."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("earlier_prompt", ROOT.parent /
    "brainstorming-family-20261124-v1" / "generation.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
prior.ROOT = ROOT
prior.MODEL = "gpt-6.2-sol"
ARMS = {"single": 1, "independent": 10, "sequential": 10}


def freeze():
    source = prior.load(ROOT.parent / "brainstorming-family-20261124-v1" / "generation-plan.remote.json")
    assert not source["reserved_questions_opened"] and not source["reference_text_in_prompts"]
    plan = {**source, "model": prior.MODEL, "cells": source["cells"][:2],
            "evaluation": "First 300 visible words; isolated model-pinned assistant calls",
            "api_key_used": False, "paid_provider_token_usage_available": False}
    assert [q["fold"] for q in plan["cells"]] == [0, 1]
    prior.save(ROOT / "generation-plan.remote.json", plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(json.dumps({"model": prior.MODEL, "questions": 2, "scored_words": 300}))


def status():
    result = []
    for q in (0, 1):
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
        assert q in (0, 1) and 0 <= slot < ARMS[arm]
        {"prompt": prior.next_prompt, "ingest": prior.ingest}[op](q, arm, slot)
