"""Use the signed-in subscription to score the closed development bank."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "membership-direct-20261122"))
import grade_via_subscription as judge


def run(archive_union):
    judge.ROOT = judge.ROOT.rsplit("/", 1)[0] + "/topic-coverage-20261123-v1"
    judge.LOCAL = Path(__file__).resolve().parents[2] / "results/topic-coverage-20261123"
    judge.SSH[1:1] = ["-o", "ControlPath=none", "-o", "ServerAliveInterval=10",
                     "-o", "ServerAliveCountMax=2"]
    if archive_union:
        judge.ROOT += "/archive-rubric-v2"
    prep = json.loads(judge.remote(["cat", judge.ROOT + "/scoring-submission.json"]))
    ids = [prep["preparation_job"]]
    if not archive_union:
        jobs = json.loads(judge.remote(["cat", judge.ROOT + "/submission.json"]))
        ids.append(jobs["generation_array"])
    deadline = time.monotonic() + 64800
    status = judge.score("status")
    while not status["ready"]:
        states = judge.remote(["sacct", "-n", "-X", "-j", ",".join(ids), "-o", "State"])
        if any(term in states for term in (b"FAILED", b"CANCELLED", b"TIMEOUT", b"OUT_OF_MEMORY")):
            raise judge.GradingError("an upstream Slurm job failed")
        if time.monotonic() >= deadline:
            raise judge.GradingError("generation is still pending or running")
        time.sleep(45)
        status = judge.score("status")
    assert status["preflight"]["passed"]
    assert not set(status["first"]) - set(status["validated"])
    manifest = judge.score("manifest")
    assert manifest["model"] == judge.MODEL
    if archive_union:
        assert len(manifest["packets"]) == 61
    else:
        assert manifest["logical_cells"] == 220
    pending = [(label, p["sha256"]) for label, p in sorted(manifest["packets"].items())
               if label not in status["first"]]
    for start in range(0, len(pending), 6):
        with ThreadPoolExecutor(max_workers=6) as pool:
            active = {pool.submit(judge.grade, label, sha): label
                      for label, sha in pending[start:start + 6]}
            for f in as_completed(active):
                judge.report({"packet": active[f], **f.result()})
    name = "archive-union-aggregate.json" if archive_union else "topic-matrix-aggregate.json"
    out = judge.ROOT + "/" + name
    if not judge.remote(["sh", "-c", 'if test -e "$1"; then printf yes; fi', "sh", out]):
        program = ["union_archive.py"] if archive_union else ["measure.py", "aggregate"]
        judge.report(json.loads(judge.remote(["python3", judge.ROOT + "/" + program[0], *program[1:]])))
    judge.save_aggregate(name, json.loads(judge.remote(["cat", out])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-union", action="store_true")
    try:
        run(parser.parse_args().archive_union)
    except judge.GradingError as error:
        raise SystemExit(str(error))
