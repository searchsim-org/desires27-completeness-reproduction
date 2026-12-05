"""Generate one paired, reference-free Qwen development comparison per shard."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

RUN = Path(__file__).resolve().parent
SOURCE = RUN.parent / "topic-coverage-20261123-v1"
MODEL = "Qwen/Qwen2.5-7B-Instruct"
REVISION = "a09a35458c702b33eeacc393d103063234e8bc28"
SNAPSHOT = Path("__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen2.5-7B-Instruct/snapshots") / REVISION
ARMS = ("society", "solo")
ASPECTS = ("whose interests are affected", "competing goals", "costs and benefits",
           "implementation constraints", "exceptions and conditions", "longer-term effects")
CEILING = 24000
TURN_CAP = 160
TURNS = 20
SEED = 2026112703


def load(path):
    return json.loads(path.read_text())


def store(path, value):
    with path.open("x") as out:
        json.dump(value, out, indent=2)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    source = load(SOURCE / "plan.remote.json")
    assert source["development_only"] and source["reference_text_in_prompts"] is False
    shards = [(idx, c) for idx, c in enumerate(source["cells"]) if c["family"] == "qwen"]
    assert [c["fold"] for _, c in shards] == list(range(5))
    cells = []
    for idx, cell in shards:
        db = SOURCE / f"generation-{idx:02d}.sqlite"
        assert file_digest(db) == load(SOURCE / f"generation-{idx:02d}-receipt.json")["database_sha256"]
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
            events = [json.loads(row[0]) for row in conn.execute('select payload from events')]
        for rep in (1, 2):
            by_role = sorted((r for r in events if r["rep"] == rep and r["policy"] == "standpoint"),
                             key=lambda r: r["sequence"])
            assert [r["sequence"] for r in by_role] == list(range(10))
            assert all(not r["references_used"] and r["issue"] == cell["issue"] for r in by_role)
            roles = [{k: p[k] for k in ("initial_display_name", "role", "standpoint_brief")}
                     for p in cell["profiles"]]
            cells.append({**{k:cell[k] for k in ("fold", "question", "issue")}, "rep": rep,
                          "roles": roles, "starts": by_role})
    scorer = RUN / "score.py"
    store(RUN / "plan.remote.json", {"cells": cells, "code_sha256": file_digest(Path(__file__)),
          "source_plan_sha256": file_digest(SOURCE / "plan.remote.json"),
          "scorer_sha256": file_digest(scorer), "analysis_sha256": file_digest(RUN / "analysis.py"),
          "model": MODEL, "revision": REVISION, "continuation_budget": CEILING,
          "turn_cap": TURN_CAP, "max_turns": TURNS, "seed": SEED, "aspects": ASPECTS,
          "protocol_sha256": file_digest(RUN / "protocol.md"),
          "reserved_questions_opened": False})
    print(json.dumps({"pairs": len(cells), "continuation_budget": CEILING, "reserved_opened": False}))


def run(shard):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    plan = load(RUN / "plan.remote.json")
    assert plan["code_sha256"] == file_digest(Path(__file__))
    assert not plan["reserved_questions_opened"]
    cell = plan["cells"][shard]
    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    tokenizer = AutoTokenizer.from_pretrained(str(SNAPSHOT), local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(SNAPSHOT), local_files_only=True, dtype=torch.bfloat16,
        device_map="cuda", attn_implementation="sdpa"
    ).eval()

    def excerpt(text, n):
        return tokenizer.decode(tokenizer.encode(text, add_special_tokens=False)[:n],
                                skip_special_tokens=True).strip()

    full_start = "\n\n".join(f"[{i+1}] {record['text']}"
                             for i, record in enumerate(cell["starts"]))
    compact_start = "\n".join(f"[{i+1}] {excerpt(record['text'], 48)}"
                              for i, record in enumerate(cell["starts"]))
    out = {}
    for arm in ARMS:
        shared = [""] * len(ASPECTS)
        private = [""] * (10 if arm == "society" else 1)
        turns = []
        spent = 0
        for t in range(TURNS):
            role_no = t % 10
            aspect_no = t % len(ASPECTS)
            slot = role_no if arm == "society" else 0
            p = cell["roles"][role_no]
            record = "\n".join(f"{ASPECTS[i]}: {clip}" for i, clip in enumerate(shared) if clip)
            start = full_start if t == 0 else compact_start
            prompt = (
                _prompt('matched-start-20261127', 'run.107.16').format(format(cell['question'], ''), format(p['initial_display_name'], ''), format(p['role'], ''), format(p['standpoint_brief'], ''), format(start, ''), format(record or '(empty)', ''), format(private[slot] or '(empty)', ''), format(ASPECTS[aspect_no], ''))
            )
            rendered = tokenizer.apply_chat_template([{"role": "user", "content": prompt}],
                                                      tokenize=False, add_generation_prompt=True)
            inputs = tokenizer(rendered, add_special_tokens=False, return_tensors="pt").to("cuda")
            n = inputs["input_ids"].shape[1]
            if spent + n + TURN_CAP > CEILING:
                break
            seed = int(digest([SEED, cell["fold"], cell["rep"], t])[:8], 16) % (2**31)
            if t == 0 and arm == "solo":
                event = out["society"]["turns"][0]
                assert (event["prompt"], event["seed"], event["input_tokens"]) == (prompt, seed, n)
                answer, output_tokens = event["text"], event["output_tokens"]
            else:
                torch.manual_seed(seed)
                with torch.inference_mode():
                    tokens = model.generate(**inputs, max_new_tokens=TURN_CAP, do_sample=True,
                             temperature=.7, top_p=.9, pad_token_id=tokenizer.eos_token_id)[0, n:].tolist()
                answer = tokenizer.decode(tokens, skip_special_tokens=True).strip()
                output_tokens = len(tokens)
            assert answer
            spent += n + output_tokens
            turns.append({"turn": t, "role_slot": role_no, "aspect": aspect_no, "seed": seed,
                          "input_tokens": n, "output_tokens": output_tokens, "prompt": prompt, "text": answer})
            shared[aspect_no] = excerpt(answer, 64)
            private[slot] = excerpt(answer, 144)
        assert 0 < spent <= CEILING and len(turns) >= 12
        out[arm] = {"turns": turns, "input_tokens": sum(v["input_tokens"] for v in turns),
                    "output_tokens": sum(v["output_tokens"] for v in turns), "unused": CEILING-spent}
    assert out["society"]["turns"][0] == out["solo"]["turns"][0]
    store(RUN / f"pair-{shard:02d}.remote.json", {"fold": cell["fold"], "rep": cell["rep"],
          "plan_sha256": file_digest(RUN / "plan.remote.json"), "arms": out})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--shard", type=int)
    args = parser.parse_args()
    freeze() if args.freeze else run(args.shard)
