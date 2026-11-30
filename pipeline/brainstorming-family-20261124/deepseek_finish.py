"""Finish the one DeepSeek prefix that lacked a previously issued response."""
from study_prompts import prompt as _prompt
import json
import os
import sqlite3
import subprocess
import sys

import generation

ROOT = generation.ROOT
sys.path.insert(0, str(ROOT.parent / "parallel-rq-code-v1"))
from confirm_budgeted import DeepStage, digest


def main():
    assert os.environ.get("SLURM_JOB_ID")
    generated = ROOT / "generations"
    plan = generation.load(ROOT / "generation-plan.remote.json")
    assert plan["model"] == "deepseek-flash" and len(list(generated.glob("*.json"))) == 84
    db = ROOT / "requests.sqlite"
    with sqlite3.connect(db.as_uri()+"?mode=ro", uri=True) as conn:
        previously_issued = {r[0] for r in conn.execute('select id from requests')}
    needed = []
    for q in range(5):
        existing = [p for p in generated.glob(f"{q}-sequential-*.json")]
        n = sum(len(generation.load(p)["text"].split()) for p in existing)
        if n < 600:
            needed.append((q,len(existing),n))
    assert len(needed) == 1
    fold, slot, n = needed[0]
    sequence = ROOT/"prefix-completion"
    (sequence/"raw.remote").mkdir(parents=True)
    stage = DeepStage(sequence, .005, digest([plan,fold,slot]), "brainstorming-deepseek-prefix-completion-v1")
    try:
        while slot < 10 and n < 600:
            identifier = f"{fold}-sequential-{slot}"
            assert identifier not in previously_issued and not (generated/(identifier+".json")).exists()
            args = ["python3", str(ROOT/"generation.py"), "next", str(fold), "sequential", str(slot)]
            row = json.loads(subprocess.check_output(args))
            prompt = _prompt('brainstorming-family-20261124', 'deepseek_finish.40.21')
            r = stage.batch([dict(id=identifier,prompt=prompt+row["prompt"],max_tokens=384)])[identifier]
            assert r["state"] == "completed" and r["text"].strip()
            u = r["raw"]["usage"]
            generation.save(generated/(identifier+".json"), {"model": plan["model"],
                            "served_model":r["served_model"], "text":r["text"], "finish_reason":r["stop"],
                            "provider_usage":{"input_tokens":u["prompt_tokens"],"output_tokens":u["completion_tokens"]}})
            n += len(r["text"].split())
            slot += 1
    finally:
        stage.close()
    assert n >= 600
    print(json.dumps({"fold":fold,"sequential_words":n,"charged_or_reserved":stage.spent}))


if __name__ == "__main__":
    main()
