"""Close a hosted family comparison and retrieve its aggregate results."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"adaptive-exploration-20261123"))
from judge_matches import judge


def run(family, job_id):
    assert family in ("gemma", "deepseek") and job_id.isdecimal()
    top = judge.ROOT.rsplit("/", 1)[0] + f"/brainstorming-family-20261124-{family}"
    judge.ROOT = top + "/scoring-run"
    judge.LOCAL = Path(__file__).resolve().parents[2] / "results/topic-coverage-20261123"
    status = judge.score("status")
    if status["preflight"] is None:
        p = json.loads(judge.remote(["cat", judge.ROOT+"/scoring/preflight-manifest.json"]))
        judge.report({"preflight": judge.grade("check", p["packets"]["check"]["sha256"])})
    assert judge.score("status")["preflight"]["passed"]

    script = ["python3", judge.ROOT+"/visible_budget.py"]
    if not judge.score("status")["ready"]:
        deadline = time.monotonic() + 5400
        while time.monotonic() < deadline:
            n = int(judge.remote(["sh", "-c", 'find "$1" -maxdepth 1 -name "*.json" | wc -l',
                                  "sh", top+"/generations"]))
            state = judge.remote(["sacct", "-X", "-n", "-j", job_id, "-o", "State"])
            if n == 105:
                mode = "prepare"
                break
            if any(s in state for s in (b"COMPLETED", b"FAILED", b"TIMEOUT", b"CANCELLED")):
                mode = "prepare-ready"
                break
            time.sleep(25)
        else:
            raise judge.GradingError("generation is still pending or running")
        try:
            judge.report(json.loads(judge.remote(script+[mode])))
        except judge.GradingError:
            if mode == "prepare-ready":
                raise judge.GradingError("the generation ended before all five questions reached both checkpoints")
            raise

    m = judge.score("manifest")
    status = judge.score("status")
    pending = [(label, p["sha256"]) for label,p in m["packets"].items()
               if label != "check" and label not in status["validated"]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(judge.grade, label, digest): label for label,digest in pending}
        for job in as_completed(jobs):
            judge.report({"packet": jobs[job], **job.result()})
    for mode, remote, local in (
        ("aggregate", "gpt-brainstorming-aggregate.json", f"{family}-brainstorming-aggregate.json"),
        ("shared", "shared-questions-aggregate.json", f"{family}-shared-300-aggregate.json"),
    ):
        path = judge.ROOT + "/" + remote
        if not judge.remote(["sh", "-c", 'if test -s "$1"; then printf yes; fi', "sh", path]):
            judge.report(json.loads(judge.remote(script+[mode])))
        judge.save_aggregate(local, json.loads(judge.remote(["cat", path])))


if __name__ == "__main__":
    try:
        run(*sys.argv[1:])
    except judge.GradingError as e:
        raise SystemExit(str(e))
