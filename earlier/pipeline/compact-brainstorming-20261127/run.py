"""Frozen paired evaluation of compact-memory brainstorming from the question."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

RUN = Path(__file__).resolve().parent
SOURCE = RUN.parent / "topic-coverage-20261123-v1"
PINS = {
    "qwen": ("models--Qwen--Qwen2.5-7B-Instruct", "a09a35458c702b33eeacc393d103063234e8bc28"),
    "mistral": ("models--mistralai--Mistral-7B-Instruct-v0.3", "c170c708c41dac9275d15a8fff4eca08d52bab71"),
}
CEILING = 3600
SEED = 2026112719


def load(path):
    return json.loads(path.read_text())


def store(path, data):
    with path.open("x") as handle:
        json.dump(data, handle, indent=2)


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    source = load(SOURCE / "plan.remote.json")
    assert source["development_only"] and not source["reference_text_in_prompts"]
    cells = []
    for index, cell in enumerate(source["cells"]):
        if cell["family"] not in PINS:
            continue
        db = SOURCE / f"generation-{index:02d}.sqlite"
        receipt = load(SOURCE / f"generation-{index:02d}-receipt.json")
        assert file_digest(db) == receipt["database_sha256"]
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
            events = [json.loads(row[0]) for row in conn.execute('select payload from events')]
        for rep in (1, 2):
            independent = sorted((r for r in events if r["rep"] == rep and r["policy"] == "standpoint"),
                                 key=lambda r: r["sequence"])
            assert [r["sequence"] for r in independent] == list(range(10))
            assert all(not r["references_used"] and r["issue"] == cell["issue"] for r in independent)
            assert sum(r["input_tokens"]+r["output_tokens"] for r in independent) <= CEILING
            roles = [{k: p[k] for k in ("initial_display_name", "role", "standpoint_brief")}
                     for p in cell["profiles"]]
            cells.append({**{k: cell[k] for k in ("family", "fold", "question", "issue")}, "rep": rep,
                          "roles": roles, "independent": independent})
    assert len(cells) == 20
    store(RUN / "plan.remote.json", {
        "cells": cells, "source_sha256": file_digest(SOURCE / "plan.remote.json"),
        "hashes": {f: file_digest(RUN / f) for f in ("run.py", "analysis.py", "score.py", "protocol.md")},
        "pins": PINS, "token_ceiling": CEILING, "seed": SEED, "reserved_questions_opened": False,
    })
    print(json.dumps({"paired_runs":len(cells), "ceiling":CEILING, "families":list(PINS)}))


def run(family):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    plan = load(RUN / "plan.remote.json")
    assert file_digest(Path(__file__)) == plan["hashes"]["run.py"]
    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    folder, revision = PINS[family]
    model_path = Path("__COMPLETENESS_MODEL_CACHE__") / folder / "snapshots" / revision
    tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(str(model_path), local_files_only=True,
        dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa").eval()

    def excerpt(text, size):
        return tokenizer.decode(tokenizer.encode(text, add_special_tokens=False)[:size],
                                skip_special_tokens=True).strip()

    for cell in [c for c in plan["cells"] if c["family"] == family]:
        dest = RUN / f"pair-{family}-{cell['fold']}-{cell['rep']}.remote.json"
        if dest.exists():
            assert load(dest)["plan_sha256"] == file_digest(RUN / "plan.remote.json")
            continue
        roles = [f"{p['initial_display_name']}, {p['role']}. {p['standpoint_brief']}" for p in cell["roles"]]
        rounds = []
        remaining = CEILING
        for turn, indices in enumerate((range(5), range(5, 10), range(10))):
            memories = []
            for earlier in rounds:
                lines = [line.strip() for line in earlier["text"].splitlines() if line.strip()]
                headings = [line.split(" | ", 1)[0] for line in lines
                            if re.match(r"^\s*(?:[-*]|\d+[.)])\s+", line)]
                source = "\n".join(headings[:14]) if headings else earlier["text"]
                memories.append(excerpt(source, 144 // len(rounds)))
            record = "\n".join(memories) or "(empty)"
            briefs = "\n".join(f"{i+1}. {roles[i]}" for i in indices)
            prompt = (
                _prompt('compact-brainstorming-20261127', 'run.103.16').format(format(cell['question'], ''), format(briefs, ''), format(record, ''))
            )
            rendered = tokenizer.apply_chat_template([{"role":"user","content":prompt}],
                                                      tokenize=False,add_generation_prompt=True)
            inputs = tokenizer(rendered,add_special_tokens=False,return_tensors="pt").to("cuda")
            n = inputs.input_ids.shape[1]
            cap = min(1150, remaining-n) if turn == 0 else remaining-n
            if turn == 2 and cap < 192:
                break
            assert cap >= 192 and n + cap <= CEILING
            seed = int(digest([SEED,family,cell["fold"],cell["rep"],turn])[:8],16) % (2**31)
            torch.manual_seed(seed)
            with torch.inference_mode():
                ids = model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,
                    pad_token_id=tokenizer.eos_token_id)[0,n:].tolist()
            answer = tokenizer.decode(ids,skip_special_tokens=True).strip()
            assert answer
            rounds.append({"prompt":prompt,"text":answer,"input_tokens":n,"output_tokens":len(ids),
                           "seed":seed,"output_cap":cap})
            remaining -= n+len(ids)
        assert len(rounds)>=2 and 0<=remaining<CEILING
        store(dest,{"family":family,"fold":cell["fold"],"rep":cell["rep"],"solo":rounds,
                    "remaining":remaining,"plan_sha256":file_digest(RUN/"plan.remote.json")})
        print(f"completed {family} pair {cell['fold']}/{cell['rep']}",flush=True)
        del inputs, ids
    del model


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--freeze",action="store_true")
    parser.add_argument("--family",choices=PINS)
    args=parser.parse_args()
    freeze() if args.freeze else run(args.family)
