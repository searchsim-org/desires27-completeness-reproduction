"""the cluster fallback using Google's pinned full-precision Gemma checkpoint."""
import json
import os
from pathlib import Path
import sys

from run import CAP, MAIN_ARMS, MODEL, PLAN, ROOT, prompts

CHECKPOINT = "google/gemma-4-31B-it"
REVISION = "842da3794eaa0b77d5f08bae87a17459d91ff475"
CACHE = "__COMPLETENESS_MODEL_CACHE__"


def fetch():
    from huggingface_hub import snapshot_download

    path = snapshot_download(CHECKPOINT, revision=REVISION, cache_dir=CACHE,
                             allow_patterns=["*.json", "*.jinja", "*.safetensors"],
                             max_workers=3, token=False)
    assert Path(path).name == REVISION
    receipt = {"checkpoint": CHECKPOINT, "revision": REVISION, "snapshot": path}
    prompts.safe_replace(ROOT / "checkpoint.json", receipt)
    print(json.dumps({"checkpoint": CHECKPOINT, "revision": REVISION}), flush=True)


def generate():
    import torch
    from transformers import AutoModelForMultimodalLM, AutoTokenizer

    assert os.environ.get("SLURM_JOB_ID") and torch.cuda.is_available()
    receipt = prompts.read(ROOT / "checkpoint.json")
    assert receipt["revision"] == REVISION and Path(receipt["snapshot"]).name == REVISION
    plan = prompts.read(PLAN)
    assert not plan["reserved_questions_opened"] and not plan["references_visible_to_generation"]
    tokenizer = AutoTokenizer.from_pretrained(receipt["snapshot"], local_files_only=True, padding_side="left")
    model = AutoModelForMultimodalLM.from_pretrained(receipt["snapshot"], dtype=torch.bfloat16,
                                                      device_map="balanced", local_files_only=True,
                                                      attn_implementation="sdpa").eval()
    print(json.dumps({"gpu_count": torch.cuda.device_count(), "device_map": model.hf_device_map}),
          flush=True)
    pad = tokenizer.pad_token_id
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or [])
    device = model.get_input_embeddings().weight.device
    history = {(cell["fold"], rep, arm): [] for cell in plan["main"] for rep in (1, 2) for arm in MAIN_ARMS}
    for slot in range(10):
        batches = []
        for (fold, rep, arm), previous in history.items():
            prompt = prompts.prompt_main(plan["main"][fold], slot, arm, previous)
            key = prompts.digest([REVISION, fold, rep, arm, slot, prompt, CAP])
            path = ROOT / "generations" / f"main-{MODEL}-{fold}-{rep}-{arm}-{slot:02d}.json"
            if path.exists():
                row = prompts.read(path)
                assert row["recipe"] == key and row["checkpoint_revision"] == REVISION
                previous.append(row["text"])
                continue
            rendered = tokenizer.apply_chat_template([{"role": "user", "content": prompt}],
                                                      tokenize=False, add_generation_prompt=True,
                                                      enable_thinking=False)
            batches.append((path, key, previous, rendered))
        for offset in range(0, len(batches), 4):
            batch = batches[offset:offset+4]
            enc = tokenizer([b[-1] for b in batch], padding=True, add_special_tokens=False,
                            return_tensors="pt").to(device)
            torch.manual_seed(20261127 + slot * 100 + offset)
            width = enc["input_ids"].shape[1]
            with torch.inference_mode():
                out = model.generate(**enc, max_new_tokens=CAP, do_sample=True, temperature=.7, top_p=.9,
                                     pad_token_id=pad, disable_compile=True)
            generated = out[:, width:].tolist()
            for i, ((path, key, previous, _), tokens) in enumerate(zip(batch, generated, strict=True)):
                end = next((j + 1 for j, tok in enumerate(tokens) if tok in eos_ids), len(tokens))
                tokens = tokens[:end]
                text = tokenizer.decode(tokens, skip_special_tokens=True)
                assert text.strip() and len(tokens) <= CAP
                row = {"recipe": key, "model": MODEL, "served_model": CHECKPOINT, "slot": slot,
                       "checkpoint_revision": REVISION, "text": text, "thinking_tokens": 0,
                       "reasoning_reported": False, "stop_reason": "max_tokens" if len(tokens) == CAP else "stop",
                       "usage": {"input_tokens": int(enc["attention_mask"][i].sum().item()),
                                 "output_tokens": len(tokens)}}
                prompts.safe_replace(path, row)
                previous.append(text)
        print(json.dumps({"completed_through_turn": slot + 1,
                          "saved": len(list((ROOT / "generations").glob("*.json")))}), flush=True)
    assert len(list((ROOT / "generations").glob("*.json"))) == 200


if __name__ == "__main__":
    {"fetch": fetch, "generate": generate}[sys.argv[1]]()
