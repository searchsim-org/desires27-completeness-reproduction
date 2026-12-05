"""Run the matched-provider-output extension for Opus and Fable on the cluster."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
MODELS = {"fable": "claude-fable-5-2", "opus": "claude-opus-5-5"}
MODEL = MODELS[ROOT.name.split("-", 1)[0]]
PLAN = ROOT / "plan.remote.json"
ARCHIVE_WORDS = 300
RATES = {}
MAIN_ARMS = ("independent", "sequential")
APPROVED_CEILING = 58.00
STAGE = ROOT.name
SONNET_ROOT = BASE / "claude-brainstorming-20261127-v1"
spec = importlib.util.spec_from_file_location("sonnet_reference", SONNET_ROOT / "run.py")
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)


def freeze():
    source_path = SONNET_ROOT / "plan.remote.json"
    source = baseline.read(source_path)
    assert not source["reserved_questions_opened"] and source["main_repetitions"] == [1, 2]
    assert len(source["main"]) == 5 and source["main_output_cap_per_turn"] == 256
    plan = {
        "main": source["main"], "archive": [], "main_model": MODEL, "main_repetitions": [1, 2],
        "main_output_cap_per_turn": 256, "reserved_questions_opened": False,
        "references_visible_to_generation": False, "adaptive_thinking": True,
        "main_file_prefix": "adaptive", "effort": "low",
        "source_code_sha256": baseline.digest((SONNET_ROOT / "run.py").read_text()),
        "generation_code_sha256": baseline.digest(Path(__file__).read_text()),
    }
    if PLAN.exists():
        assert baseline.read(PLAN) == plan
    else:
        baseline.write(PLAN, plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(baseline.json.dumps({"model": MODEL, "paired_runs": 10, "calls": 200}), flush=True)


def generate():
    plan = baseline.read(PLAN)
    assert plan["generation_code_sha256"] == baseline.digest(Path(__file__).read_text())
    assert plan["source_code_sha256"] == baseline.digest((SONNET_ROOT / "run.py").read_text())
    assert not plan["reserved_questions_opened"] and not plan["references_visible_to_generation"]
    # Reuse the tested budget lock and reservation code with this run's paths.
    baseline.ROOT = ROOT
    baseline.STAGE = STAGE
    baseline.AUTHORIZED_CAP = APPROVED_CEILING
    provider = baseline.Provider()

    def sequence(cell, rep, arm):
        history = []
        for slot in range(10):
            prompt = baseline.prompt_main(cell, slot, arm, history)
            row = provider.call("adaptive", cell["fold"], rep, arm, slot, MODEL, prompt, 256)
            history.append(row["text"])
        print(baseline.json.dumps({"fold": cell["fold"], "rep": rep, "arm": arm,
                                   "turns": len(history), "nonempty": sum(bool(x.strip()) for x in history)}),
              flush=True)

    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(sequence, cell, rep, arm)
                for cell in plan["main"] for rep in (1, 2) for arm in MAIN_ARMS]
        for job in as_completed(jobs):
            job.result()
    assert len(list((ROOT / "generations").glob("adaptive-*.json"))) == 200


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
