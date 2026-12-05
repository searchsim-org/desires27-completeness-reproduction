"""Common-seed direct synthesis for the frozen unit-coverage roster rules."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

BASE = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
RUN = Path(__file__).resolve().parent
SOURCE = BASE / "replay-v3-replications-v1"
ARCHIVE_CODE = BASE / "parallel-rq-code-v1"
sys.path.insert(0, str(ARCHIVE_CODE))
sys.path.insert(0, str(ARCHIVE_CODE / "explicit-protocol-code-v1"))
from confirm_design import PINS, digest, seed_for
from confirm_explicit_prepare import checked_plan, initial_bank

SELECTORS = {"complementary", "top_individual", "random"}


def load(path):
    return json.loads(path.read_text())


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def save_new(path, value):
    with path.open("x") as output:
        json.dump(value, output, indent=2)


def main():
    assert os.environ.get("SLURM_JOB_ID"), "Run this on the cluster through Slurm"
    input_rosters = RUN / "literal-rosters.remote.json"
    rosters = load(input_rosters)
    plan = checked_plan()
    expected = set(plan["allowed_issues"])
    assert len(expected) == 5 and plan["repetitions"] == [1, 2]
    assert {(r["issue"], r["selector"]) for r in rosters} == {
        (q, sel) for q in expected for sel in SELECTORS}
    assert len(rosters) == 15
    for r in rosters:
        assert set(r["selection_training_issues"]) == expected - {r["issue"]}
        assert len(set(r["candidate_ids"])) == 10
        assert Counter(c.split(":")[0] for c in r["candidate_ids"]) == {"mistral": 5, "qwen": 5}

    snapshots = load(SOURCE / "annotation-bank-receipt.json")
    assert snapshots["complete"] is True
    metadata = {
        "protocol": "unit-union-membership-direct-v1",
        "code_sha256": file_hash(Path(__file__)),
        "roster_sha256": file_hash(input_rosters),
        "archive_plan_sha256": file_hash(SOURCE / "plan.json"),
        "selectors": sorted(SELECTORS),
        "folds": 5, "repetitions": [1, 2],
        "initial_answer_reuse": "Same archived fresh answers by question, run and candidate",
        "synthesis": "Pinned Qwen finalizer and existing direct prompt",
        "paired_finalizer_seed": "One common seed per question and repetition across selectors",
        "max_input_tokens": 8192, "max_output_tokens": 768, "temperature": .7, "top_p": .9,
        "logical_endpoints": 30, "maximum_new_generation_calls": 30,
        "no_references_in_generation": True, "reserved_questions_opened": False,
    }
    save_new(RUN / "synthesis-freeze.json", metadata)
    template = load(SOURCE / "prompt-templates.json")["templates"]["final_synthesis"]
    questions = {r["issue_sha256"]: r["question"] for r in load(SOURCE / "questions-only.json")}
    assert set(questions) == expected
    initial = initial_bank(plan)
    model_id, revision, folder = PINS["qwen"]
    snapshot = Path("__COMPLETENESS_MODEL_CACHE__") / folder / "snapshots" / revision
    assert snapshot.is_dir()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    accelerator = torch.cuda.get_device_name(0)
    assert "A100" in accelerator
    runtime = {"device": accelerator, "torch": torch.__version__, "cuda": torch.version.cuda,
               "dtype": "bfloat16", "partition": os.environ["SLURM_JOB_PARTITION"]}
    print(json.dumps({"generation_runtime": runtime}), flush=True)
    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token_id = tokenizer.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(
        str(snapshot), local_files_only=True, dtype=torch.bfloat16,
        device_map="cuda", attn_implementation="sdpa",
    ).eval()

    db = sqlite3.connect(RUN / "direct-endpoints.remote.sqlite")
    db.execute("create table endpoints(key text primary key, payload text not null)")
    db.execute("create table attempts(key text primary key, state text not null)")
    db.commit()
    cache = {}
    outputs = []
    for roster in sorted(rosters, key=lambda r: (r["fold"], r["selector"])):
        issue = roster["issue"]
        for rep in (1, 2):
            members = {c: initial[issue, rep, c] for c in roster["candidate_ids"]}
            assert all(m["text"].strip() and not m["references_used"] for m in members.values())
            contributions = {c: m["text"] for c, m in members.items()}
            prompt = "Question: " + questions[issue] + "\n" + template + "\nContributions:\n" + json.dumps(contributions)
            seed = seed_for("final", issue, rep)
            event = digest([prompt, seed, model_id, revision])
            if event not in cache:
                db.execute("insert into attempts values(?, 'started')", (event,))
                db.commit()
                rendered = tokenizer.apply_chat_template(
                    [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
                inputs = tokenizer(rendered, add_special_tokens=False, return_tensors="pt").to("cuda")
                n = inputs["input_ids"].shape[1]
                assert n <= 8192, "Input exceeds the fixed allowance"
                torch.manual_seed(seed)
                with torch.inference_mode():
                    result = model.generate(**inputs, max_new_tokens=768, do_sample=True,
                                            temperature=.7, top_p=.9, pad_token_id=tokenizer.pad_token_id)
                tokens = result[0, n:].tolist()
                text = tokenizer.decode(tokens, skip_special_tokens=True)
                assert text.strip(), "Empty final answer"
                cache[event] = {"text": text, "input_tokens": n, "output_tokens": len(tokens),
                                "at_cap": len(tokens) == 768, "seed": seed}
                db.execute("update attempts set state='completed' where key=?", (event,))
            out = {"fold": roster["fold"], "issue": issue, "selector": roster["selector"],
                   "repetition": rep, "source_id": event, "initial_members": roster["candidate_ids"],
                   **cache[event]}
            db.execute("insert into endpoints values(?, ?)",
                       (digest([issue, rep, roster["selector"]]), json.dumps(out)))
            db.commit()
            outputs.append(out)
    assert len(outputs) == 30
    assert not db.execute("select 1 from attempts where state!='completed'").fetchall()
    db.close()
    receipt = {**metadata, "complete": True, "model_id": model_id, "model_revision": revision,
               "logical_final_answers": len(outputs), "physical_generation_calls": len(cache),
               "slurm_job_id": os.environ["SLURM_JOB_ID"], "runtime": runtime,
               "database_sha256": file_hash(RUN / "direct-endpoints.remote.sqlite"),
               "full_length_outputs": sum(o["at_cap"] for o in outputs),
               "raw_processing_remote": True, "paid_API_calls": 0}
    save_new(RUN / "synthesis-receipt.json", receipt)
    print(json.dumps({"complete": True, "logical_final_answers": len(outputs),
                      "physical_generation_calls": len(cache), "paid_API_calls": 0}))


if __name__ == "__main__":
    main()
