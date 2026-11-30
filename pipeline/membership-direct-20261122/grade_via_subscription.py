"""Relay frozen packets through the signed-in Codex CLI without local case files."""
from study_prompts import prompt as _prompt
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import time

ROOT = "__COMPLETENESS_ARCHIVE__/interview-design-20261118/membership-direct-20261122-v1"
MODEL = "gpt-6.1-terra"
CLI_OPTIONS = []
LOCAL = Path(__file__).resolve().parents[2] / "results" / "membership-direct-20261122"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "__COMPLETENESS_SSH_HOST__"]
INSTRUCTIONS = (
    _prompt('membership-direct-20261122', 'grade_via_subscription.20.4').encode("utf-8")
)


class GradingError(RuntimeError):
    pass


def remote(args, payload=None):
    call = subprocess.run(SSH + [shlex.join(args)], input=payload if payload is not None else b"",
                          capture_output=True, timeout=65)
    if call.returncode:
        raise GradingError(f"the cluster command failed (exit {call.returncode})")
    return call.stdout


def score(operation, label=None, payload=None):
    args = ["python3", ROOT + "/score.py", operation]
    if label is not None:
        assert re.fullmatch(r"check|[0-9]{3}", label)
        args.append(label)
    return json.loads(remote(args, payload))


def ask_codex(packet):
    env = {k: v for k, v in os.environ.items()
           if k not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE"}}
    env["RUST_LOG"] = "off"
    with tempfile.TemporaryDirectory(prefix="membership-grade-") as work:
        args = ["codex", "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
                "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                "-m", MODEL, "-c", 'forced_login_method="chatgpt"',
                "-c", 'web_search="disabled"', "-C", work, "--json", *CLI_OPTIONS, "-"]
        call = subprocess.run(args, input=INSTRUCTIONS + packet, env=env, cwd=work,
                              capture_output=True, timeout=480)
    if call.returncode:
        diagnostic = (call.stdout + call.stderr).lower()
        if any(word in diagnostic for word in (b"usage limit", b"rate limit", b"quota")):
            raise GradingError("subscription limit reached")
        if b"not supported" in diagnostic and b"model" in diagnostic:
            raise GradingError("configured model unavailable on subscription")
        raise GradingError(f"Codex CLI failed (exit {call.returncode})")
    completion = False
    last = None
    for line in call.stdout.splitlines():
        e = json.loads(line)
        if e["type"] == "turn.completed":
            completion = True
        if e["type"] in {"item.started", "item.completed"}:
            item = e["item"]
            if item["type"] not in {"reasoning", "agent_message"}:
                raise GradingError("grading invocation produced an unexpected tool event")
            if e["type"] == "item.completed" and item["type"] == "agent_message":
                last = item["text"]
    if not completion or not last:
        raise GradingError("incomplete grading invocation")
    return last


def grade(label, packet_hash):
    args = ["python3", ROOT + "/score.py", "read", label]
    packet = remote(args)
    if not packet or not re.fullmatch(r"[0-9a-f]{64}", packet_hash):
        raise GradingError("invalid frozen packet metadata")
    # The scorer verifies the serialized file hash before returning the packet.
    # The wire hash records the exact bytes actually delivered to the reviewer.
    output = ask_codex(packet)
    return score("ingest", label,
                 json.dumps({"model": MODEL, "output": output, "packet_sha256": packet_hash,
                             "wire_sha256": sha256(packet).hexdigest()}).encode())


def report(data):
    print(json.dumps(data), flush=True)


def save_aggregate(name, aggregate):
    path = LOCAL / name
    if path.exists():
        if json.loads(path.read_text()) != aggregate:
            raise GradingError(f"local aggregate differs from the cluster: {name}")
    else:
        with path.open("x") as f:
            json.dump(aggregate, f, indent=2)
    report({"aggregate": str(path)})


def run(wait_seconds, workers, controls_only):
    status = score("status")
    if status["preflight"] is None:
        if "check" in status["first"]:
            raise GradingError("the stored first preflight response needs remote recovery")
        manifest = json.loads(remote(["cat", ROOT + "/scoring/preflight-manifest.json"]))
        assert manifest["model"] == MODEL
        report({"preflight": grade("check", manifest["packets"]["check"]["sha256"])})
        status = score("status")
    if not status["preflight"]["passed"]:
        raise GradingError("synthetic preflight failed; natural packets remain closed")
    if controls_only:
        return
    submission = json.loads(remote(["cat", ROOT + "/submission.json"]))
    job_ids = [submission["generation_job"], submission["scoring_job"]]
    assert all(job.isdecimal() for job in job_ids)
    stop = time.monotonic() + wait_seconds
    while not status["ready"]:
        if time.monotonic() >= stop:
            raise GradingError("generation or packet preparation is still pending")
        states = remote(["sacct", "-n", "-X", "-j", ",".join(job_ids), "-o", "State"])
        if any(s in states for s in (b"FAILED", b"CANCELLED", b"TIMEOUT", b"OUT_OF_MEMORY")):
            raise GradingError("upstream Slurm job failed")
        time.sleep(min(25, max(0, stop - time.monotonic())))
        status = score("status")

    if not status["complete"]:
        manifest = score("manifest")
        assert manifest["model"] == MODEL
        if set(status["first"]) - set(status["validated"]):
            raise GradingError("a stored first response needs remote recovery")
        pairs = [(label, row["sha256"]) for label, row in sorted(manifest["packets"].items())
                 if label != "check" and label not in status["first"]]
        for offset in range(0, len(pairs), workers):
            with ThreadPoolExecutor(max_workers=workers) as pool:
                jobs = {pool.submit(grade, label, packet_hash): label
                        for label, packet_hash in pairs[offset:offset + workers]}
                for f in as_completed(jobs):
                    report({"completed": jobs[f], **f.result()})
        report(score("aggregate"))

    aggregate = json.loads(remote(["cat", ROOT + "/membership-direct-aggregate.json"]))
    assert aggregate["raw_processing_remote"] and aggregate["folds"] == 5
    assert not aggregate["reserved_questions_opened"]
    assert len(aggregate["contrasts"]) == 8
    save_aggregate("matched-aggregate.json", aggregate)
    transition_path = ROOT + "/coverage-transitions-aggregate.json"
    known = remote(["sh", "-c", 'if test -e "$1"; then printf yes; fi', "sh", transition_path])
    if not known:
        report(json.loads(remote(["python3", ROOT + "/coverage_transitions.py"])))
    transitions = json.loads(remote(["cat", transition_path]))
    assert transitions["folds"] == 5 and transitions["metric"] == "full"
    save_aggregate("coverage-transitions-aggregate.json", transitions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait-seconds", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 7))
    parser.add_argument("--controls-only", action="store_true")
    args = parser.parse_args()
    try:
        run(args.wait_seconds, args.workers, args.controls_only)
    except GradingError as e:
        parser.exit(1, f"{e}\n")
    except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError, AssertionError):
        parser.exit(1, "Transport timed out or returned invalid metadata. No cases printed.\n")
