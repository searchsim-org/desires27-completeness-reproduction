"""Run the established subscription scorer and retain only the local aggregate."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "membership-direct-20261122"))
import grade_via_subscription as relay

BASE = "__COMPLETENESS_ARCHIVE__/interview-design-20261118"
relay.LOCAL = HERE.parents[1] / "results" / "completeness-fast-track-20261127"
relay.MODEL = "gpt-6.1-terra"
relay.SSH[1:1] = ["-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2"]


def read_manifest(name):
    doc = json.loads(relay.remote(["cat", relay.ROOT + "/scoring/" + name]))
    assert doc["model"] == relay.MODEL
    return doc


def wait_for_generation(pair_count, directory=None):
    directory = directory or relay.ROOT
    job = relay.remote(["cat", relay.ROOT + "/job-id"]).decode().strip().split(";", 1)[0]
    wait_for_job(job)
    done = relay.remote(["find", directory, "-maxdepth", "1", "-name", "pair-*.remote.json"]).splitlines()
    if len(done) != pair_count:
        sys.exit(f"Generation completed with {len(done)} of {pair_count} expected records.")


def wait_for_job(job):
    assert job.isdecimal()
    while True:
        states = relay.remote(["sacct", "-n", "-X", "-P", "-j", job, "-o", "State"]).decode().splitlines()
        if any(s.split()[0] in {"FAILED", "CANCELLED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL",
                                 "DEADLINE", "PREEMPTED", "REVOKED", "BOOT_FAIL"} for s in states if s):
            sys.exit(f"Slurm job {job} has a failed shard.")
        if states and all(s == "COMPLETED" for s in states):
            return
        time.sleep(15)


def subprocess_without_tools(*args, **kwargs):
    command = args[0]
    if command[0] != "codex":
        return original_subprocess_run(*args, **kwargs)
    command = [*command[:-1], "--disable", "shell_tool", "--disable", "multi_agent",
               "--disable", "skill_search", command[-1]]
    completed = original_subprocess_run(command, *args[1:], **kwargs)
    if not completed.returncode:
        lines = [(line, json.loads(line)) for line in completed.stdout.splitlines() if line]
        errors = [i for i, (_, event) in enumerate(lines)
                  if event.get("item", {}).get("type") == "error"]
        if errors:
            final_messages = [i for i, (_, event) in enumerate(lines)
                              if event.get("type") == "item.completed"
                              and event.get("item", {}).get("type") == "agent_message"
                              and event["item"].get("text")]
            turns = [i for i, (_, event) in enumerate(lines) if event.get("type") == "turn.completed"]
            if not final_messages or not turns or not errors[-1] < final_messages[-1] < turns[-1]:
                raise relay.GradingError("stream error without a subsequent completed response")
            lines = [(line, event) for line, event in lines if event.get("item", {}).get("type") != "error"]
            completed.stdout = b"\n".join(line for line, _ in lines)
        kinds = {event["item"]["type"] for _, event in lines if "item" in event}
        if kinds - {"agent_message", "reasoning"}:
            raise relay.GradingError("unexpected event types: " + ", ".join(sorted(kinds)))
    return completed


original_subprocess_run = relay.subprocess.run
relay.subprocess.run = subprocess_without_tools


def main():
    studies = {
        "qwen": ("matched-start-20261127-v1", "gpt-6.1-terra",
                 ["reconcile_ids.py"], "matched-start-aggregate.json"),
        "mistral": ("matched-start-mistral-20261127-v1", "gpt-6.1-terra",
                    ["reconcile_ids.py"], "matched-start-mistral-aggregate.json"),
        "audit": ("matched-start-audit-20261127-v1", "gpt-6.1-sol",
                  ["continuation_audit.py", "summarize"], "matched-start-audit-aggregate.json"),
        "compact": ("compact-brainstorming-20261127-v1", "gpt-6.1-terra",
                    ["analysis.py", "summarize"], "compact-brainstorming-aggregate.json"),
        "compact-spend": ("compact-brainstorming-spend-20261127-v1", "gpt-6.1-terra",
                          ["spend_sensitivity.py", "summarize"], "compact-brainstorming-spend-aggregate.json"),
        "shared": ("shared-memory-20261127-v1", "gpt-6.1-terra",
                   ["reconcile_archive.py"], "shared-memory-aggregate.json"),
        "shared-audit": ("shared-memory-audit-20261127-v1", "gpt-6.1-sol",
                         ["audit.py", "summarize"], "shared-memory-audit-aggregate.json"),
        "compact-spend-audit": ("compact-spend-audit-20261127-v1", "gpt-6.1-sol",
                                ["audit_prefix.py", "summarize"], "compact-spend-audit-aggregate.json"),
        "compact-extend": ("compact-budget-extension-20261127-v1", "gpt-6.1-terra",
                           ["analysis.py", "summarize"], "compact-budget-extension-aggregate.json"),
        "compact-extend-audit": ("compact-extension-audit-20261127-v1", "gpt-6.1-sol",
                                 ["audit_extension.py", "summarize"], "compact-extension-audit-aggregate.json"),
        "gap": ("gap-directed-20261129-v1", "gpt-6.1-terra",
                ["measure.py", "aggregate"], "gap-directed-aggregate.json"),
        "gap-audit": ("gap-directed-audit-20261129-v1", "gpt-6.1-sol",
                      ["audit.py", "aggregate"], "gap-directed-audit-aggregate.json"),
        "gap-calibration": ("gap-directed-calibration-20261129-v1", "gpt-6.1-terra",
                            ["calibration.py", "aggregate"], "gap-human-calibration.json"),
        "gap-argkp": ("gap-argkp-20261129-v1", "gpt-6.1-terra",
                      ["argkp.py", "aggregate"], "gap-argkp-calibration.json"),
        "gap-argkp-pool": ("gap-argkp-pool-20261129-v1", "gpt-6.1-terra",
                           ["argkp_pool.py", "aggregate"], "gap-argkp-pool-calibration.json"),
        "gap-witness": ("gap-witness-20261129-v1", "gpt-6.1-sol",
                        ["verify_witness.py", "aggregate"], "gap-argkp-witness-calibration.json"),
        "gap-argkp-by-answer": ("gap-argkp-by-answer-20261129-v1", "gpt-6.1-terra",
                                ["argkp_by_answer.py", "aggregate"], "gap-argkp-by-answer.json"),
        "gap-contrastive": ("gap-contrastive-20261129-v1", "gpt-6.1-sol",
                            ["verify_witness.py", "aggregate"], "gap-argkp-contrastive-calibration.json"),
        "gap-wild-dev": ("gap-directed-wildscope-20261129-v1/scoring-run", "gpt-6.1-terra",
                         ["wildscope_measure.py", "aggregate"], "gap-wildscope-development.json"),
        "gap-matched-reply": ("gap-matched-reply-20261129-v1", "gpt-6.1-terra",
                              ["matched_reply.py", "aggregate"], "gap-matched-reply.json"),
        "gap-wild-reference": ("gap-directed-wildscope-20261129-v1/reference-audit", "gpt-6.1-sol",
                               ["wildscope_reference_audit.py", "aggregate"], "gap-wildscope-reference-audit.json"),
        "gap-wild-repair": ("gap-directed-wildscope-20261129-v1/scoring-repair", "gpt-6.1-terra",
                            ["wildscope_measure.py", "aggregate"], "gap-wildscope-repair.json"),
        "gap-wild-pair-audit": ("gap-directed-wildscope-20261129-v1/pair-audit", "gpt-6.1-sol",
                                ["wildscope_pair_audit.py", "aggregate"], "gap-wildscope-pair-audit.json"),
        "equal-solo": ("equal-spend-20261130-v1", "gpt-6.1-terra",
                       ["measure.py", "aggregate"], "gap-wild-equal-spend.json"),
        "cheap-route": ("cheap-route-20261130-v1", "gpt-6.1-terra",
                        ["cheap_measure.py", "aggregate"], "gap-wild-cheap-route.json"),
        "nli-judge": ("nli-pooled-judge-20261130-v1", "gpt-6.1-terra",
                       ["pooled_judge.py", "aggregate"], "gap-nli-pooled-judge.json"),
        "nli-shortlist": ("nli-shortlist-judge-20261130-v1", "gpt-6.1-terra",
                          ["pooled_judge.py", "aggregate"], "gap-nli-shortlist-judge.json"),
        "equal-solo-audit": ("equal-spend-audit-20261130-v1", "gpt-6.1-sol",
                             ["audit_spend.py", "aggregate"], "gap-wild-equal-spend-audit.json"),
        "nli-placebo": ("nli-placebo-20261130-v1", "gpt-6.1-terra",
                       ["placebo.py", "aggregate"], "gap-nli-placebo.json"),
        "cheap-route-audit": ("cheap-route-audit-20261130-v1", "gpt-6.1-sol",
                              ["audit_spend.py", "aggregate"], "gap-wild-cheap-route-audit.json"),
        "paired-gold": ("paired-coverage-gold-20261130-v1", "gpt-6.1-sol",
                          ["paired.py", "aggregate"], "paired-coverage-gold-20261130.json"),
        "paired-dev": ("paired-coverage-development-20261130-v1", "gpt-6.1-sol",
                         ["live.py", "aggregate"], "paired-coverage-development-20261130.json"),
        "paired-confirm": ("paired-coverage-confirmation-20261130-v1", "gpt-6.1-sol",
                             ["live.py", "aggregate"], "paired-coverage-confirmation-20261130.json"),
        "paired-dev-audit": ("paired-coverage-dev-audit-20261130-v1", "gpt-6.1-terra",
                              ["audit_live.py", "aggregate"], "paired-coverage-development-audit-20261130.json"),
        "paired-confirm-audit": ("paired-coverage-confirm-audit-20261130-v1", "gpt-6.1-terra",
                                  ["audit_live.py", "aggregate"], "paired-coverage-confirmation-audit-20261130.json"),
        "brainstorm-confirm": ("brainstorming-confirmation-20261130-v1", "gpt-6.1-sol",
                               ["live.py", "aggregate"], "brainstorming-confirmation-20261130.json"),
        "brainstorm-audit": ("brainstorming-confirmation-audit-20261130-v1", "gpt-6.1-terra",
                             ["audit.py", "aggregate"], "brainstorming-confirmation-audit-20261130.json"),
        "compact-audit": ("compact-brainstorming-audit-20261127-v1", "gpt-6.1-sol",
                          ["audit.py", "summarize"], "compact-brainstorming-audit-aggregate.json"),
    }
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-packets", type=int)
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--study", choices=studies, default="qwen")
    args = parser.parse_args()
    limit = args.max_packets
    folder, model, command, output = studies[args.study]
    relay.ROOT = BASE + "/" + folder
    relay.MODEL = model
    state = relay.score("status")
    if state["preflight"] is None:
        result = relay.grade("check", read_manifest("preflight-manifest.json")["packets"]["check"]["sha256"])
        relay.report({"preflight": result})
        state = relay.score("status")
    if not state["preflight"]["passed"]:
        sys.exit("Controls failed; natural cases remain closed.")
    if args.controls_only:
        return
    if not state["ready"]:
        if args.study.endswith("audit"):
            sys.exit("Audit packet preparation needs to finish.")
        if args.study in {"equal-solo", "cheap-route", "paired-dev", "paired-confirm"}:
            job = relay.remote(["cat", relay.ROOT + "/job-id"]).decode().strip().split(";", 1)[0]
            wait_for_job(job)
            relay.report(json.loads(relay.remote(["python3", relay.ROOT + "/" + command[0], "prepare"])))
        elif args.study in {"gap-wild-dev", "gap-wild-repair"}:
            generation_dir = relay.ROOT.rsplit("/", 1)[0] + "/development"
            if args.study == "gap-wild-repair":
                generation_dir += "-repair"
            for receipt in (generation_dir + "/job-id", relay.ROOT + "/prepare-job-id"):
                job = relay.remote(["cat", receipt]).decode().strip().split(";", 1)[0]
                wait_for_job(job)
        else:
            is_spend = args.study == "compact-spend"
            wait_for_generation(20 if args.study.startswith("compact") or args.study == "shared" else 10,
                                BASE + "/compact-brainstorming-20261127-v1" if is_spend else None)
            prepare_script = {"compact-spend": "spend_sensitivity.py", "gap": "measure.py"}.get(
                args.study, "analysis.py")
            relay.report(json.loads(relay.remote(["python3", relay.ROOT + "/" + prepare_script, "prepare"])))
        state = relay.score("status")
    if set(state["first"]) - set(state["validated"]):
        sys.exit("A first response requires evidence-validator recovery.")
    packets = read_manifest("manifest.json")["packets"]
    waiting = [(label, spec["sha256"]) for label, spec in packets.items() if label not in state["first"]]
    if limit is not None:
        waiting = waiting[:limit]
    workers = {"compact-spend": 3, "paired-confirm": 10, "paired-confirm-audit": 10, "brainstorm-confirm": 10, "brainstorm-audit": 10}.get(args.study, 6)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(relay.grade, label, digest): label for label, digest in waiting}
        failures = []
        for job in as_completed(jobs):
            label = jobs[job]
            try:
                relay.report({"packet": label, **job.result()})
            except Exception as error:
                relay.report({"packet": label, "blocked": str(error)})
                failures.append(label)
    if failures:
        sys.exit("Some packets did not complete; inspect status before resuming.")
    if limit is not None:
        return
    if args.study == "compact-spend":
        primary = relay.LOCAL / "compact-brainstorming-aggregate.json"
        while not primary.exists():
            time.sleep(15)
    if args.study == "gap-wild-repair":
        original = relay.LOCAL / "gap-wildscope-development.json"
        while not original.exists():
            time.sleep(15)
    if args.study == "nli-judge":
        jobfile = BASE + "/nli-calibration-20261130-v1/job-id"
        wait_for_job(relay.remote(["cat", jobfile]).decode().strip().split(";", 1)[0])
    aggregate = json.loads(relay.remote(["python3", relay.ROOT + "/" + command[0], *command[1:]]))
    relay.save_aggregate(output, aggregate)


if __name__ == "__main__":
    main()
