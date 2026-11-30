"""Grade only the additional direct answers with the existing subscription rubric."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import time

import grade_via_subscription as judge


def run():
    judge.ROOT += "/random-draws-20261123-v1"
    judge.SSH[1:1] = ["-o", "ControlPath=none", "-o", "ServerAliveInterval=10",
                     "-o", "ServerAliveCountMax=2"]
    jobs = json.loads(judge.remote(["cat", judge.ROOT + "/submission.json"]))
    deadline = time.monotonic() + 5400
    status = judge.score("status")
    while not status["ready"]:
        states = judge.remote(["sacct", "-n", "-X", "-j", ",".join(jobs.values()), "-o", "State"])
        if any(s in states for s in (b"FAILED", b"CANCELLED", b"TIMEOUT", b"OUT_OF_MEMORY")):
            raise judge.GradingError("a follow-up Slurm job failed")
        if time.monotonic() >= deadline:
            raise judge.GradingError("generation or packet preparation is still pending")
        time.sleep(25)
        status = judge.score("status")
    assert status["preflight"]["passed"]
    assert not set(status["first"]) - set(status["validated"])
    manifest = judge.score("manifest")
    assert manifest["model"] == judge.MODEL and len(manifest["packets"]) == 31
    pending = [(k, v["sha256"]) for k, v in sorted(manifest["packets"].items())
               if k not in status["first"]]
    for offset in range(0, len(pending), 6):
        with ThreadPoolExecutor(max_workers=6) as pool:
            queue = {pool.submit(judge.grade, k, digest): k for k, digest in pending[offset:offset + 6]}
            for f in as_completed(queue):
                judge.report({"packet": queue[f], **f.result()})
    out = judge.ROOT + "/balanced-random-aggregate.json"
    if judge.remote(["sh", "-c", 'if test -e "$1"; then printf yes; fi', "sh", out]) == b"":
        judge.report(json.loads(judge.remote(["python3", judge.ROOT + "/followup.py", "aggregate"])))
    judge.save_aggregate(Path(out).name, json.loads(judge.remote(["cat", out])))


if __name__ == "__main__":
    try:
        run()
    except judge.GradingError as error:
        raise SystemExit(str(error))
