"""Run signed-in GPT generations with no prompt or response files written locally."""
from study_prompts import prompt as _prompt
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "membership-direct-20261122"))
from grade_via_subscription import remote

REMOTE = "__COMPLETENESS_ARCHIVE__/interview-design-20261118/brainstorming-family-20261124-v1"
ARMS = {"single": 1, "independent": 10, "sequential": 10}


def generate(prompt, model):
    env = {k: v for k, v in os.environ.items()
           if k not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE"}}
    env["RUST_LOG"] = "off"
    with tempfile.TemporaryDirectory(prefix="brainstorm-generation-") as work:
        args = ["codex", "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
                "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                "-m", model, "-c", 'forced_login_method="chatgpt"', "-c", 'web_search="disabled"',
                "-C", work, "--json", "-"]
        start = _prompt('brainstorming-family-20261124', 'hosted.27.16')
        process = subprocess.run(args, input=(start + prompt).encode(), env=env, cwd=work,
                                 capture_output=True, timeout=420)
    if process.returncode:
        raise RuntimeError("signed-in generation failed")
    answer, usage = None, None
    for line in process.stdout.splitlines():
        record = json.loads(line)
        if record["type"] in {"item.started", "item.completed"}:
            item = record["item"]
            if item["type"] not in {"reasoning", "agent_message"}:
                raise RuntimeError("generation attempted a tool call")
            if record["type"] == "item.completed" and item["type"] == "agent_message":
                answer = item["text"]
        elif record["type"] == "turn.completed":
            usage = record.get("usage", {})
    if not answer or usage is None:
        raise RuntimeError("no completed result")
    return {"model": model, "text": answer, "provider_usage": usage}


def group(fold, arm):
    for slot in range(ARMS[arm]):
        ids = [str(fold), arm, str(slot)]
        script = ["python3", REMOTE + "/generation.py"]
        row = json.loads(remote(script + ["next"] + ids))
        if row.get("already_done"):
            continue
        result = generate(row["prompt"], row["model"])
        receipt = remote(script + ["ingest"] + ids, json.dumps(result).encode())
        print(receipt.decode().strip(), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        pending = [pool.submit(group, q, arm) for arm in ("single", "independent", "sequential")
                   for q in range(5)]
        for f in as_completed(pending):
            f.result()
