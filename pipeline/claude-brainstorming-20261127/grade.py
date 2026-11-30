"""Relay blinded Claude grading packets through the existing subscription scorer."""
from study_prompts import prompt as _prompt
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "membership-direct-20261122"))
import grade_via_subscription as relay

relay.MODEL = "gpt-6.1-terra"
relay.INSTRUCTIONS += (
    _prompt('claude-brainstorming-20261127', 'grade.15.4').encode("utf-8")
)


def controls():
    state = relay.score("status")
    check = state["preflight"]
    if check is None:
        assert "check" not in state["first"]
        path = relay.ROOT + "/scoring/preflight-manifest.json"
        manifest = json.loads(relay.remote(["cat", path]))
        assert manifest["model"] == relay.MODEL
        check = relay.grade("check", manifest["packets"]["check"]["sha256"])
    relay.report({"preflight": check})
    if not check["passed"]:
        sys.exit("Controls failed; natural cases stay closed.")


def measure():
    state = relay.score("status")
    script = ["python3", relay.ROOT + "/measure.py"]
    if not state["ready"]:
        relay.report(json.loads(relay.remote(script + ["prepare"])))
    manifest = relay.score("manifest")
    assert manifest["model"] == relay.MODEL
    assert not set(state["first"]) - set(state["validated"])
    pending = [(label, row["sha256"]) for label, row in manifest["packets"].items()
               if label not in state["first"]]
    for attempt in range(3):
        failures = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            for offset in range(0, len(pending), 6):
                jobs = [(label, sha, pool.submit(relay.grade, label, sha))
                        for label, sha in pending[offset:offset+6]]
                for label, sha, f in jobs:
                    try:
                        relay.report({"packet": label, **f.result()})
                    except relay.GradingError as error:
                        relay.report({"packet": label, "attempt": attempt + 1, "failure": str(error)})
                        if "quota" in str(error) or "subscription limit" in str(error):
                            raise
                        failures.append((label, sha))
        if not failures:
            break
        state = relay.score("status")
        assert not set(state["first"]) - set(state["validated"])
        pending = [(label, sha) for label, sha in failures if label not in state["first"]]
        if not pending:
            break
        if attempt == 2:
            sys.exit("Some packets never produced an eligible response. Stored responses are intact.")
        time.sleep(2)
    result = json.loads(relay.remote(script + ["aggregate"]))
    relay.LOCAL.mkdir(parents=True, exist_ok=True)
    relay.save_aggregate("results.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--study", choices=("claude", "deepseek", "opus", "fable", "gpt",
                                            "gemma", "gemma-local", "gpt-five", "exchange",
                                            "exchange-audit", "exchange-compact",
                                            "exchange-compact-audit", "exchange-compact-random",
                                            "exchange-compact-factorial-audit"), default="claude")
    args = parser.parse_args()
    study = {"exchange": "targeted-exchange-20261127",
             "exchange-audit": "targeted-exchange-audit-20261127",
             "exchange-compact-audit": "targeted-exchange-compact-audit-20261127",
             "exchange-compact-random": "targeted-exchange-compact-random-20261127",
             "exchange-compact-factorial-audit": "targeted-exchange-compact-factorial-audit-20261127",
             "exchange-compact": "targeted-exchange-compact-20261127"}.get(
                 args.study, f"{args.study}-brainstorming-20261127")
    if args.study.endswith("-audit"):
        relay.MODEL = "gpt-6.1-sol"
    if args.study.startswith("exchange"):
        for feature in ("shell_tool", "multi_agent", "skill_search"):
            relay.CLI_OPTIONS.extend(("--disable", feature))
    relay.ROOT = f"__COMPLETENESS_ARCHIVE__/interview-design-20261118/{study}-v1"
    relay.LOCAL = HERE.parents[1] / "results" / study
    controls()
    if not args.controls_only:
        measure()
