"""Continue the archived solo brainstorm to the informed society's realized cost."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "gap-directed-wildscope-20261129-v1" / "development-repair"
MODEL = "__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen2.5-7B-Instruct/snapshots/a09a35458c702b33eeacc393d103063234e8bc28"
MIN_REPLY = 96


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    temp = path.with_suffix(".pending")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(path)


def parts(text):
    starts = list(re.finditer(r"(?m)^\s*(?:\*\*)?([1-9])[.)][ \t]", text))
    if len(starts) < 2 or [int(m.group(1)) for m in starts] != list(range(1, len(starts) + 1)):
        return [text]
    return [text[m.start():starts[i+1].start() if i + 1 < len(starts) else len(text)].strip()
            for i, m in enumerate(starts)]


def freeze():
    source = SOURCE / "plan.remote.json"
    prior = load(source)
    assert len(prior["development"]) == 12 and not prior["replication_opened"]
    traces = {f"thread-{i:02d}.remote.json": digest(SOURCE / f"thread-{i:02d}.remote.json")
              for i in range(12)}
    plan = {"source_sha256": digest(source), "traces": traces, "code_sha256": digest(Path(__file__)),
            "threads": 12, "replication_opened": False}
    dest = ROOT / "plan.remote.json"
    if dest.exists():
        assert load(dest) == plan
    else:
        save(dest, plan)
    print(json.dumps({"threads": len(traces), "replication_opened": False}))


def generate():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    planpath = ROOT / "plan.remote.json"
    plan = load(planpath)
    sourcepath = SOURCE / "plan.remote.json"
    assert plan["code_sha256"] == digest(Path(__file__)) and plan["source_sha256"] == digest(sourcepath)
    assert torch.cuda.is_available() and not plan["replication_opened"]
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(MODEL, local_files_only=True, dtype=torch.bfloat16,
                                                device_map="cuda", attn_implementation="sdpa").eval()
    prior = load(sourcepath)
    for i, row in enumerate(prior["development"]):
        name = f"thread-{i:02d}.remote.json"
        dest = ROOT / name
        if dest.exists():
            assert load(dest)["plan_sha256"] == digest(planpath)
            continue
        old_path = SOURCE / name
        assert digest(old_path) == plan["traces"][name]
        old = load(old_path)
        assert not old["replication_opened"] and old["plan_sha256"] == plan["source_sha256"]
        shared, solo = old["arms"]["informed"], old["arms"]["solo"]
        budget, spent = shared["tokens"], solo["tokens"]
        assert spent <= budget
        records = []
        views = [p for a in solo["answers"] for p in parts(a["text"])]
        while True:
            brief = "\n".join("- " + " ".join(v.split()[:22]) for v in views[-12:])
            q = row["question"]
            seed = 2026113000 + i * 1000 + len(records)
            prompt = (_prompt('equal-spend-20261130', 'run.84.22').format(format(q, ''), format(brief, '')))
            templated = tokenizer.apply_chat_template([{"role":"user","content":prompt}], tokenize=False,
                                                      add_generation_prompt=True)
            encoded = tokenizer(templated, add_special_tokens=False, return_tensors="pt")
            n = encoded.input_ids.shape[1]
            cap = min(1000, budget - spent - n)
            if cap < MIN_REPLY:
                break
            encoded = encoded.to("cuda")
            torch.manual_seed(seed)
            with torch.inference_mode():
                ids = model.generate(**encoded, max_new_tokens=cap, do_sample=True, temperature=0.7,
                                     top_p=0.9, pad_token_id=tokenizer.eos_token_id)[0, n:].tolist()
            text = tokenizer.decode(ids, skip_special_tokens=True).strip()
            records.append({"text": text, "input_tokens": n, "output_tokens": len(ids),
                            "cap": cap, "seed": seed, "prompt": prompt})
            spent += n + len(ids)
            if text:
                views.extend(parts(text))
        assert spent <= budget
        save(dest, {"index": i, "domain": row["domain"], "plan_sha256": digest(planpath),
                    "old_tokens": solo["tokens"], "budget": budget, "tokens": spent,
                    "residual": budget - spent, "extra": records, "replication_opened": False})
        print(json.dumps({"index":i, "calls":len(records), "budget":budget,
                          "tokens":spent, "residual":budget-spent}), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("operation", choices=("freeze", "generate"))
    {"freeze": freeze, "generate": generate}[cli.parse_args().operation]()
