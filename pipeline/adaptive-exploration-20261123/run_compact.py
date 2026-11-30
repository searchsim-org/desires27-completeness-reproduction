"""Run compact single-agent controls while reusing both frozen society trajectories."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys

RUN = Path(__file__).resolve().parent
BASE = RUN.parent
PREVIOUS = BASE / "adaptive-exploration-20261123-v1"
sys.path.insert(0, str(BASE / "parallel-rq-code-v1"))
from confirm_design import PINS

ARMS = ("fixed_society", "adaptive_society", "adaptive_single_qwen", "adaptive_single_mistral")
TURNS = 6
CAP = 256
SEED = 2026112311


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2)


def freeze():
    old = read(PREVIOUS / "plan.remote.json")
    assert not old["reserved_questions_opened"] and len(old["cells"]) == 5
    caps = []
    for shard, cell in enumerate(old["cells"]):
        _, index, events = archived(shard)
        def cost(record):
            return record["input_tokens"] + record["output_tokens"]

        shared = sum(cost(row) for row in cell["initial"]) + cost(events["facets"])
        shared += cost(events["society:ledger:start"])
        totals = [shared + sum(cost(events[t[k]]) for t in index["arms"][arm]["turns"]
                               for k in ("response", "ledger_update"))
                  for arm in ARMS[:2]]
        caps.append(min(totals))
    old.update(code=sha256(Path(__file__).read_bytes()).hexdigest(), common_token_ceilings=caps,
               comparison="reuse society runs and one 1280-token starting call per single-agent family",
               original_plan_sha256=sha256((PREVIOUS / "plan.remote.json").read_bytes()).hexdigest())
    write(RUN / "plan.remote.json", old)
    print(json.dumps({"cells": 5, "common_token_ceilings": caps, "paid_API_calls": 0}))


def archived(shard):
    source = PREVIOUS / f"generation-{shard:02d}.sqlite"
    index = read(PREVIOUS / f"index-{shard:02d}.remote.json")
    assert sha256(source.read_bytes()).hexdigest() == index["generation_sha256"]
    with sqlite3.connect("file:" + str(source) + "?mode=ro", uri=True) as db:
        retained = [(e, h, r) for e, h, r in db.execute('select id,digest,payload from events')
                    if not e.startswith("adaptive_single")]
    return retained, index, {e: json.loads(r) for e, _, r in retained}


def parse_json(text, fallback):
    decoder = json.JSONDecoder()
    for offset, char in enumerate(text):
        if char in "[{":
            try:
                value, _ = decoder.raw_decode(text[offset:])
            except ValueError:
                continue
            if isinstance(value, type(fallback)):
                return value
    return fallback


def brief(p):
    return f"{p['initial_display_name']}, {p['role']}. {p['standpoint_brief']}"


def advance(raw, sources, ledger):
    accepted = 0
    normalized = {" ".join(q.casefold().split()) for entries in ledger for q in entries}
    for item in parse_json(raw, []):
        if not isinstance(item, list) or len(item) != 3:
            continue
        facet, source, quote = item
        if type(facet) is not int or not 1 <= facet <= len(ledger):
            continue
        if type(source) is not int or not 1 <= source <= len(sources) or not isinstance(quote, str):
            continue
        quote = quote.strip()
        signature = " ".join(quote.casefold().split())
        if (12 <= len(quote) <= 200 and quote in sources[source - 1] and signature not in normalized
                and len(ledger[facet - 1]) < 5):
            ledger[facet - 1].append(quote)
            normalized.add(signature)
            accepted += 1
    return accepted


def run(shard):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    plan = read(RUN / "plan.remote.json")
    assert plan["code"] == sha256(Path(__file__).read_bytes()).hexdigest()
    cell = plan["cells"][shard]
    models = {}
    for family, (model_id, revision, folder) in PINS.items():
        path = Path("__COMPLETENESS_MODEL_CACHE__") / folder / "snapshots" / revision
        tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True,
                 dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa").eval()
        models[family] = (tokenizer, model)
    database = RUN / f"generation-{shard:02d}.sqlite"
    db = sqlite3.connect(database)
    db.execute("create table if not exists events (id text primary key, digest text, payload text)")
    shared, original, _ = archived(shard)
    db.executemany("insert or ignore into events values (?,?,?)", shared)
    db.commit()

    def generate(event, prompt, family, cap, seed_slot, sample=True):
        seed = int(digest([SEED, shard, seed_slot])[:8], 16) % (2**31)
        recipe = digest([prompt, family, cap, seed, sample])
        old = db.execute('select digest,payload from events where id = ?', (event,)).fetchone()
        if old:
            assert old[0] == recipe
            return json.loads(old[1])["text"]
        tokenizer, model = models[family]
        rendered = tokenizer.apply_chat_template([{"role": "user", "content": prompt}],
                                                 tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(rendered, add_special_tokens=False, return_tensors="pt").to("cuda")
        length = inputs["input_ids"].shape[1]
        assert length + cap <= 8192, (event, length)
        torch.manual_seed(seed)
        options = {"temperature": .7, "top_p": .9} if sample else {}
        with torch.inference_mode():
            tokens = model.generate(**inputs, max_new_tokens=cap, do_sample=sample,
                                    pad_token_id=tokenizer.eos_token_id, **options)[0, length:].tolist()
        text = tokenizer.decode(tokens, skip_special_tokens=True)
        result = dict(text=text, input_tokens=length, output_tokens=len(tokens), cap=cap, family=family)
        db.execute("insert into events values (?,?,?)", (event, recipe, json.dumps(result)))
        db.commit()
        return text

    question = cell["question"]
    profiles = cell["members"]
    roster = "\n".join(map(brief, profiles))
    base = f"Question: {question}\nAvailable analytical briefs:\n{roster}"
    raw_facets = generate("facets", base + _prompt('adaptive-exploration-20261123', 'run_compact.154.43'),
                          "qwen", 160, "facets", False)
    facets = list(dict.fromkeys(s.strip() for s in parse_json(raw_facets, [])
                  if isinstance(s, str) and 3 <= len(s.strip()) <= 100))
    fallback = ["affected groups", "competing goals", "implementation constraints",
                "distribution of costs and benefits", "longer-term consequences", "exceptions and alternatives"]
    facets = list(dict.fromkeys(facets + fallback))[:6]
    headings = "\n".join(f"{i}. {f}" for i, f in enumerate(facets, 1))

    def update(event, ledger, sources):
        history = "\n".join(f"{i}. {s}" for i, s in enumerate(sources, 1))
        prompt = (_prompt('adaptive-exploration-20261123', 'run_compact.167.18').format(format(question, ''), format(headings, ''), format(json.dumps(ledger, ensure_ascii=False), ''), format(history, '')))
        raw = generate(event, prompt, "qwen", 640 if len(sources) > 1 else 200, event, False)
        return advance(raw, sources, ledger)

    index = {arm: original["arms"][arm] for arm in ARMS[:2]}
    for arm in ARMS[2:]:
        prefix = arm + ":"
        prompt = (base + _prompt('adaptive-exploration-20261123', 'run_compact.180.25'))
        initial = [generate(prefix + "initial:0", prompt, arm.removeprefix("adaptive_single_"),
                            1280, "compact-initial")]
        ledger = [[] for _ in facets]
        init_event = prefix + "ledger:start"
        init_entries = update(init_event, ledger, initial)
        last_asked = [-1 for _ in facets]
        turns = []
        for t in range(TURNS):
            f = min(range(len(facets)), key=lambda i: (len(ledger[i]), last_asked[i], i))
            last_asked[f] = t
            p = profiles[t % len(profiles)]
            family = arm.removeprefix("adaptive_single_")
            prompt = (base + _prompt('adaptive-exploration-20261123', 'run_compact.195.29').format(format(brief(p), ''), format(json.dumps(dict(zip(facets, ledger)), ensure_ascii=False), ''), format(facets[f], '')))
            response = prefix + f"turn:{t}"
            ledger_event = prefix + f"ledger:{t}"
            answer = generate(response, prompt, family, CAP, f"turn:{t}")
            entries = update(ledger_event, ledger, [answer])
            turns.append({"facet": f, "speaker_slot": t, "entries_added": entries,
                          "response": response, "ledger_update": ledger_event})
        index[arm] = {"initial_ledger": init_event, "initial_entries": init_entries, "turns": turns}
    db.close()
    path = RUN / f"index-{shard:02d}.remote.json"
    write(path, {"fold": shard, "arms": index, "facets": facets,
                 "generation_sha256": sha256(database.read_bytes()).hexdigest()})
    print(json.dumps({"fold": shard, "arms": len(index), "paid_API_calls": 0}))


if __name__ == "__main__":
    assert os.environ.get("SLURM_JOB_ID")
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--shard", type=int)
    args = parser.parse_args()
    freeze() if args.freeze else run(args.shard)
