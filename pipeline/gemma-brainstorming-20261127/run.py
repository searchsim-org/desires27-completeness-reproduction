"""Run the common five-question brainstorming comparison through the configured gateway."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
MODEL = "gemma4-31b-it"
PLAN = ROOT / "plan.remote.json"
MAIN_ARMS = ("independent", "sequential")
ARCHIVE_WORDS = 300
RATES = {}
CAP = 256
SONNET = BASE / "claude-brainstorming-20261127-v1"
spec = importlib.util.spec_from_file_location("matched_prompts", SONNET / "run.py")
prompts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prompts)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    original = prompts.read(SONNET / "plan.remote.json")
    assert original["main_repetitions"] == [1, 2] and not original["reserved_questions_opened"]
    assert original["main_output_cap_per_turn"] == CAP
    assert [x["fold"] for x in original["main"]] == list(range(5))
    plan = {"main": original["main"], "archive": [], "main_model": MODEL, "main_repetitions": [1, 2],
            "main_output_cap_per_turn": CAP, "reserved_questions_opened": False,
            "references_visible_to_generation": False,
            "adaptive_thinking": True,
            "source_code_sha256": digest(SONNET / "run.py"),
            "generation_code_sha256": digest(Path(__file__))}
    if PLAN.exists():
        assert prompts.read(PLAN) == plan
    else:
        prompts.write(PLAN, plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(json.dumps({"model": MODEL, "questions": 5, "paired_repetitions": 10,
                      "generation_calls": 200, "output_cap_per_call": CAP}))


def connect():
    profile = Path("__COMPLETENESS_GATEWAY_PROFILE__")
    env = {k.strip(): v.strip().strip(chr(34) + chr(39)) for k, _, v in
           (line.partition("=") for line in profile.read_text().splitlines())
           if k.strip() in {"__COMPLETENESS_GATEWAY_TOKEN_KEY__", "__COMPLETENESS_GATEWAY_URL_KEY__"}}
    base = env["__COMPLETENESS_GATEWAY_URL_KEY__"].rstrip("/")
    parsed = urlsplit(base)
    assert parsed.scheme == "https" and str(parsed.hostname).endswith("__COMPLETENESS_GATEWAY_DOMAIN__")
    if not base.endswith("/v1"):
        base += "/v1"
    return base + "/chat/completions", {"Authorization": "Bearer " + env["__COMPLETENESS_GATEWAY_TOKEN_KEY__"],
                                       "Content-Type": "application/json"}


def request(url, headers, body):
    req = Request(url, headers=headers, data=json.dumps(body).encode())
    for attempt in range(3):
        try:
            with urlopen(req, timeout=240) as response:
                return json.load(response)
        except HTTPError as e:
            if attempt == 2 or e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"configured gateway returned HTTP {e.code}") from None
        except (TimeoutError, URLError):
            if attempt == 2:
                raise
        time.sleep(12 * (attempt + 1))


def generate():
    assert os.environ.get("SLURM_JOB_ID")
    plan = prompts.read(PLAN)
    assert plan["generation_code_sha256"] == digest(Path(__file__))
    assert plan["source_code_sha256"] == digest(SONNET / "run.py")
    assert not plan["reserved_questions_opened"] and not plan["references_visible_to_generation"]
    url, headers = connect()

    def group(args):
        cell, rep, arm = args
        history = []
        for slot in range(10):
            path = ROOT / "generations" / f"main-{MODEL}-{cell['fold']}-{rep}-{arm}-{slot:02d}.json"
            prompt = prompts.prompt_main(cell, slot, arm, history)
            body = {"model": MODEL, "max_tokens": CAP, "messages": [{"role": "user", "content": prompt}]}
            key = prompts.digest(body)
            if path.exists():
                saved = prompts.read(path)
                assert saved["recipe"] == key and saved["model"] == MODEL
            else:
                result = request(url, headers, body)
                choice, = result["choices"]
                message = choice["message"]
                text = message.get("content") or ""
                usage = result["usage"]
                reason = choice.get("finish_reason")
                reported_reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
                assert usage["completion_tokens"] <= CAP
                assert text.strip() or reported_reasoning or message.get("reasoning_content")
                saved = {"recipe": key, "model": MODEL, "served_model": result["model"],
                         "text": text, "slot": slot, "thinking_tokens": reported_reasoning,
                         "reasoning_reported": bool(reported_reasoning or message.get("reasoning_content")),
                         "usage": {"input_tokens": usage["prompt_tokens"],
                                   "output_tokens": usage["completion_tokens"]},
                         "stop_reason": "max_tokens" if reason == "length" else reason}
                prompts.safe_replace(path, saved)
            history.append(saved["text"])
        print(json.dumps({"fold": cell["fold"], "rep": rep, "arm": arm,
                          "words": sum(len(t.split()) for t in history)}), flush=True)

    jobs = [(cell, rep, arm) for cell in plan["main"] for rep in (1, 2) for arm in MAIN_ARMS]
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(group, jobs))
    assert len(list((ROOT / "generations").glob("*.json"))) == 200


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
