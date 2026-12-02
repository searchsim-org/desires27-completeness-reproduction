"""Stream blinded adaptive positions through the signed-in Codex subscription."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "membership-direct-20261122"))
import grade_via_subscription as judge

ROOT = judge.ROOT.rsplit("/", 1)[0] + "/adaptive-exploration-20261124-v2"
PHASES = {"society": "5383342", "single": "5383343"}


def run(phase):
    judge.ROOT = f"{ROOT}/{phase}"
    status = judge.score("status")
    if status["preflight"] is None:
        if "check" in status["first"]:
            raise judge.GradingError("stored preflight requires recovery")
        manifest = json.loads(judge.remote(["cat", judge.ROOT + "/scoring/preflight-manifest.json"]))
        assert manifest["model"] == judge.MODEL
        judge.report({"phase": phase, "preflight": judge.grade("check", manifest["packets"]["check"]["sha256"])})
        status = judge.score("status")
    if not status["preflight"]["passed"]:
        raise judge.GradingError("scorer failed the synthetic preflight")
    stop = time.monotonic() + 10800
    while not status["ready"]:
        states = judge.remote(["sacct", "-X", "-n", "-j", PHASES[phase], "-o", "State"])
        if any(term in states for term in (b"FAILED", b"CANCELLED", b"TIMEOUT", b"DEPENDENCY")):
            raise judge.GradingError("packet preparation failed")
        if time.monotonic() >= stop:
            raise judge.GradingError("packet preparation exceeded the wait window")
        time.sleep(40)
        status = judge.score("status")
    if set(status["first"]) - set(status["validated"]):
        raise judge.GradingError("a saved response requires offline recovery")
    manifest = judge.score("manifest")
    assert manifest["model"] == judge.MODEL and not manifest["reserved_questions_opened"]
    pending = [(label, spec["sha256"]) for label, spec in sorted(manifest["packets"].items())
               if label != "check" and label not in status["validated"]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        running = {pool.submit(judge.grade, label, digest): label for label, digest in pending}
        for future in as_completed(running):
            judge.report({"phase": phase, "packet": running[future], **future.result()})
    judge.report({"phase": phase, "complete_packets": len(manifest["packets"])-1})


if __name__ == "__main__":
    assert list(sys.argv[1:]) in ([phase] for phase in PHASES)
    try:
        run(sys.argv[1])
    except judge.GradingError as error:
        raise SystemExit(str(error))
