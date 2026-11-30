"""Run the same fixed task prompts inside the approved shared DeepSeek ledger."""
from study_prompts import prompt as _prompt
import json
import os
import subprocess
import sys

import generation

CODE = generation.ROOT.parent / "parallel-rq-code-v1"
sys.path.insert(0, str(CODE))
from confirm_budgeted import DeepStage, digest


def main():
    assert os.environ.get("SLURM_JOB_ID")
    root = generation.ROOT
    plan = generation.load(root / "generation-plan.remote.json")
    assert plan["model"] == "deepseek-flash"
    (root / "raw.remote").mkdir()
    cap = .033
    stage = DeepStage(root, cap, digest(plan), "brainstorming-five-question-deepseek-v1")
    try:
        for arm, count in generation.ARMS.items():
            for slot in range(count):
                requests = []
                for q in range(5):
                    args = ["python3", str(root / "generation.py"), "next", str(q), arm, str(slot)]
                    row = json.loads(subprocess.check_output(args))
                    assert not row.get("already_done")
                    key = f"{q}-{arm}-{slot}"
                    instructions = _prompt('brainstorming-family-20261124', 'deepseek_paid.31.35')
                    requests.append(dict(id=key, prompt=instructions+row["prompt"],
                                         max_tokens=2048 if arm == "single" else 384))
                replies = stage.batch(requests)
                for key, reply in replies.items():
                    if reply["state"] == "completed" and reply["text"].strip():
                        raw = reply["raw"]["usage"]
                        generation.save(root/"generations"/(key+".json"), {
                            "model": plan["model"], "served_model": reply["served_model"],
                            "text": reply["text"], "finish_reason": reply["stop"],
                            "provider_usage": {"input_tokens": raw["prompt_tokens"],
                                               "output_tokens": raw["completion_tokens"]}})
                valid = sum(r["state"] == "completed" and bool(r["text"].strip()) for r in replies.values())
                print(json.dumps({"arm": arm, "slot": slot, "complete": valid,
                                  "charged_or_reserved": stage.spent}), flush=True)
                if valid != 5:
                    raise RuntimeError("a provider result is unresolved within the approved cap")
    finally:
        stage.close()
    assert len(list((root/"generations").glob("*.json"))) == 105


if __name__ == "__main__":
    main()
