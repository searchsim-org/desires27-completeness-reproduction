"""Run the five-question generated-token comparison with DeepSeek Flash on the cluster."""
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
PLAN = ROOT / "plan.remote.json"
MODEL = "deepseek-flash"
ARCHIVE_WORDS = 300
RATES = {}
MAIN_ARMS = ("independent", "sequential")
STAGE = "deepseek-brainstorming-20261127-v1"
CUMULATIVE = 11.20
STAGE_CAP = 0.20
SONNET_RUNNER = BASE / "claude-brainstorming-20261127-v1" / "run.py"
spec = importlib.util.spec_from_file_location("matched_prompts", SONNET_RUNNER)
matched_prompts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matched_prompts)


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, indent=2)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    source = read(BASE / "claude-brainstorming-20261127-v1" / "plan.remote.json")
    assert not source["reserved_questions_opened"] and not source["references_visible_to_generation"]
    assert [c["fold"] for c in source["main"]] == list(range(5))
    assert source["main_repetitions"] == [1, 2] and source["main_output_cap_per_turn"] == 256
    plan = {"main": source["main"], "archive": [], "main_model": MODEL, "main_repetitions": [1, 2],
            "main_output_cap_per_turn": 256, "reserved_questions_opened": False,
            "references_visible_to_generation": False, "thinking": "disabled",
            "prompt_code_sha256": sha(SONNET_RUNNER), "generation_code_sha256": sha(Path(__file__))}
    if PLAN.exists():
        assert read(PLAN) == plan
    else:
        write(PLAN, plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    (ROOT / "raw.remote").mkdir(exist_ok=True)
    print(json.dumps({"main_pairs": 10, "generation_calls": 200, "archive_calls": 0}))


def generate():
    sys.path.insert(0, str(BASE / "parallel-rq-code-v1"))
    from confirm_budgeted import API, DeepStage, digest, save
    assert read(ROOT / "authorization.json") == {"stage": STAGE, "authorized_cumulative_usd": CUMULATIVE}
    plan = read(PLAN)
    assert not plan["reserved_questions_opened"]
    assert plan["generation_code_sha256"] == sha(Path(__file__))
    assert plan["prompt_code_sha256"] == sha(SONNET_RUNNER)
    ledger_path = API / "pilot-budget.json"
    with (API / "provider-budget.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = read(ledger_path)
        provider = ledger["providers"]["deepseek"]
        assert provider["cap"] in (11, CUMULATIVE)
        provider["cap"] = CUMULATIVE
        save(ledger_path, ledger)

    sequences = {(cell["fold"], rep, arm): []
                 for cell in plan["main"] for rep in (1, 2) for arm in MAIN_ARMS}
    stage = DeepStage(ROOT, STAGE_CAP, digest(plan), STAGE)
    try:
        for slot in range(10):
            requests = []
            for (fold, rep, arm), history in sequences.items():
                cell = plan["main"][fold]
                identifier = f"main-{MODEL}-{fold}-{rep}-{arm}-{slot:02d}"
                requests.append({"id": identifier,
                                 "prompt": matched_prompts.prompt_main(cell, slot, arm, history),
                                 "max_tokens": plan["main_output_cap_per_turn"]})
            replies = stage.batch(requests)
            for (fold, rep, arm), request in zip(sequences, requests, strict=True):
                reply = replies[request["id"]]
                assert reply["state"] == "completed" and reply["text"].strip(), (request["id"], reply["state"])
                obj = reply["raw"]
                usage = obj["usage"]
                message = obj["choices"][0]["message"]
                assert not message.get("reasoning_content")
                reasoning_tokens = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
                assert not reasoning_tokens
                record = {"slot": slot, "model": MODEL, "served_model": reply["served_model"],
                          "text": reply["text"], "thinking_tokens": 0,
                          "stop_reason": "max_tokens" if reply["stop"] == "length" else reply["stop"],
                          "output_cap": request["max_tokens"], "usage": {
                             "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"]},
                          "cost_upper_usd": reply["cost"]}
                write(ROOT / "generations" / (request["id"] + ".json"), record)
                sequences[fold, rep, arm].append(reply["text"])
            print(json.dumps({"completed_turns": slot + 1, "completed_calls": 20 * (slot + 1),
                              "cost_upper_usd": stage.spent}), flush=True)
    finally:
        stage.close()
    rows = [read(p) for p in (ROOT / "generations").glob("*.json")]
    assert len(rows) == 200
    receipt = {"calls": len(rows), "cost_upper_usd": stage.spent,
               "served_models": sorted({r["served_model"] for r in rows}),
               "cumulative_upper_usd": read(ledger_path)["providers"]["deepseek"]["charged_or_reserved"]}
    write(ROOT / "generation-receipt.json", receipt)
    print(json.dumps(receipt))


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
