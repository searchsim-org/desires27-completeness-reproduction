"""Development comparison of society grounding and same-information brainstorming."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sqlite3
import sys

BASE = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
RUN = Path(__file__).resolve().parent
ARCHIVE = BASE / "replay-v3-replications-v1"
sys.path.insert(0, str(BASE / "parallel-rq-code-v1"))
from confirm_design import PINS

CAP = 256
POLICIES = ("role_only", "named_role", "standpoint", "single_sequence", "single_call")


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, indent=2)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def freeze():
    issues = read(ARCHIVE / "questions-only.json")
    assert len(issues) == 5
    profiles = read(ARCHIVE / "persona-manifest.json")
    support = {family: {c["role"]: c for c in profiles["candidates"] if c["family"] == family}
               for family in PINS}
    names = sorted(set.intersection(*(set(r) for r in support.values())))
    assert len(names) == 16 and set(PINS) == {"mistral", "qwen"}
    selected = sorted(random.Random(20261123).sample(names, 10))
    cells = []
    for family in sorted(support):
        for fold, question in enumerate(sorted(issues, key=lambda x: x["issue_sha256"])):
            cells.append({"fold": fold, "family": family, "question": question["question"],
                          "issue": question["issue_sha256"],
                          "profiles": [support[family][role] for role in selected]})
    plan = {"cells": cells, "repetitions": [1, 2], "policies": POLICIES,
            "output_caps": [2560, 5120], "reference_text_in_prompts": False,
            "development_only": True, "code_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
            "seed_scheme": "Common seeds across independent conditions within fold, family, repetition and role",
            "model_pins": PINS, "facet_selection_seed": 20261123}
    write(RUN / "plan.remote.json", plan)
    print(json.dumps({"cells": len(cells), "policies": len(POLICIES), "reserved_opened": False}))


def complete_matrix(shard):
    plan = read(RUN / "plan.remote.json")
    assert plan["code_sha256"] == sha256(Path(__file__).read_bytes()).hexdigest()
    cell = plan["cells"][shard]
    family = cell["family"]
    model_id, revision, folder = PINS[family]
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    snapshot = Path("__COMPLETENESS_MODEL_CACHE__") / folder / "snapshots" / revision
    tokenizer = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(snapshot), local_files_only=True, dtype=torch.bfloat16,
        device_map="cuda", attn_implementation="sdpa",
    ).eval()
    db = sqlite3.connect(RUN / f"generation-{shard:02d}.sqlite")
    db.execute("create table if not exists events(key text primary key, payload text not null)")
    db.execute("create table if not exists attempts(key text primary key, recipe text not null)")
    db.commit()

    def generate(policy, rep, seq, prompt, cap):
        key = digest([shard, policy, rep, seq])
        seed = int(digest([20261123, shard, rep, seq])[:8], 16) % (2**31)
        recipe = digest([prompt, cap, seed, model_id, revision])
        old = db.execute('select payload from events where key=?', (key,)).fetchone()
        if old:
            obj = json.loads(old[0])
            assert obj["recipe"] == recipe
            return obj["text"]
        db.execute("insert into attempts values (?,?)", (key, recipe))
        db.commit()
        rendered = tokenizer.apply_chat_template([{"role": "user", "content": prompt}],
                                                 tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(rendered, add_special_tokens=False, return_tensors="pt").to("cuda")
        n = inputs["input_ids"].shape[1]
        assert n + cap <= 8192
        torch.manual_seed(seed)
        with torch.inference_mode():
            tokens = model.generate(**inputs, max_new_tokens=cap, do_sample=True, temperature=.7,
                                    top_p=.9, pad_token_id=tokenizer.eos_token_id)[0, n:].tolist()
        text = tokenizer.decode(tokens, skip_special_tokens=True)
        out = {"fold": cell["fold"], "issue": cell["issue"], "family": family, "rep": rep,
               "policy": policy, "sequence": seq, "recipe": recipe, "text": text, "seed": seed,
               "input_tokens": n, "output_tokens": len(tokens), "cap": cap,
               "references_used": False}
        db.execute("insert into events values (?,?)", (key, json.dumps(out)))
        db.commit()
        return text

    common = ("Question: " + cell["question"] + "\nExplore this topic. State distinct plausible "
              "positions, why people hold them, and material conditions. Explain disagreements.")
    briefs = cell["profiles"]
    def profile(c, variant):
        role = "Analytical role: " + c["role"]
        if variant != "role_only":
            role += "\nAssigned name: " + c["initial_display_name"]
        if variant == "standpoint":
            role += "\nStandpoint brief: " + c["standpoint_brief"]
        return role

    all_briefs = "\n\n".join(profile(c, "standpoint") for c in briefs)
    for rep in plan["repetitions"]:
        for policy in ("role_only", "named_role", "standpoint"):
            for seq, c in enumerate(briefs):
                prompt = common + "\n" + profile(c, policy)
                generate(policy, rep, seq, prompt, CAP)
        prompt = common + _prompt('topic-coverage-20261123', 'run.125.26') + all_briefs
        generate("single_call", rep, 0, prompt, 10 * CAP)
        history = []
        for seq in range(20):
            prompt = (common + _prompt('topic-coverage-20261123', 'run.129.31') + profile(briefs[seq % 10], "standpoint")
                      + "\nEarlier contributions:\n" + "\n".join(history))
            history.append(generate("single_sequence", rep, seq, prompt, CAP))
    count = db.execute('select count(*) from events').fetchone()[0]
    assert count == 102
    db.close()
    write(RUN / f"generation-{shard:02d}-receipt.json",
          {"shard": shard, "family": family, "fold": cell["fold"], "physical_calls": count,
           "paired_repetitions": 2, "gpu": torch.cuda.get_device_name(0),
           "database_sha256": sha256((RUN / f"generation-{shard:02d}.sqlite").read_bytes()).hexdigest()})
    print(json.dumps({"shard": shard, "calls": count, "provider_api_calls": 0}))


if __name__ == "__main__":
    assert os.environ.get("SLURM_JOB_ID")
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--shard", type=int)
    args = parser.parse_args()
    if args.freeze:
        freeze()
    else:
        assert args.shard in range(10)
        complete_matrix(args.shard)
