"""Run the frozen development experiment on the five archived questions."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sqlite3
import sys

RUN = Path(__file__).resolve().parent
BASE = RUN.parent
ARCHIVE = BASE / "rq-development-closure-v1/single-case-census-v1"
SOURCE = BASE / "replay-v3-replications-v1"
sys.path[:0] = [str(BASE / "rq-closure-code-v1"), str(BASE / "parallel-rq-code-v1")]
from analyze import key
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
    # Exposure inputs are taken from the archived generations. Scoring references
    # and decisions are never passed to any prompt or written to this plan.
    archive = read(ARCHIVE / "plan.remote.json")
    questions = {r["issue_sha256"]: r["question"] for r in read(SOURCE / "questions-only.json")}
    profiles = {p["candidate_id"]: p for p in read(SOURCE / "persona-manifest.json")["candidates"]}
    tasks = {t["task_id"]: t["public"]["source"] for t in archive["tasks"]}
    cells = []
    for cell in sorted(archive["generation"]["cells"], key=lambda c: c["fold"]):
        if cell["selector"] != "complementary":
            continue
        issue = cell["issue"]
        ids = list(cell["candidate_ids"])
        random.Random(SEED + cell["fold"]).shuffle(ids)
        starts = []
        for member in ids:
            r = archive["sources"][key("initial", issue, member)]
            starts.append({"text": tasks[r["task_id"]], "input_tokens": r["input_tokens"],
                           "output_tokens": r["output_tokens"], "task_id": r["task_id"]})
        cells.append({"fold": cell["fold"], "issue": issue, "question": questions[issue],
                      "members": [profiles[m] for m in ids], "initial": starts})
    assert len(cells) == 5 and all(len(c["members"]) == 10 for c in cells)
    write(RUN / "plan.remote.json", {"arms": ARMS, "turns": TURNS, "cells": cells, "pins": PINS,
          "code": sha256(Path(__file__).read_bytes()).hexdigest(),
          "primary_outcome": "new fully expressed distinct reference positions after initial exploration",
          "secondary_outcomes": ["cumulative full positions", "full or substantive partial positions",
                                 "separately judged supporting considerations", "near-cap expenditure",
                                 "novelty by facet and speaker", "moderator compliance"],
          "primary_contrasts": ["adaptive society minus fixed society",
                                "adaptive society minus each adaptive single family"],
          "fixed_policy": "same predefined facet order and same speaker order across rounds",
          "adaptive_policy": "least represented facet, then least recently requested, then same predefined order",
          "expenditure": "report input/output separately and cumulative complete-turn coverage at a common token ceiling",
          "reserved_questions_opened": False})
    print(json.dumps({"cells": len(cells), "arms": len(ARMS), "turns": TURNS}))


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
    raw_facets = generate("facets", base + _prompt('adaptive-exploration-20261123', 'run.160.43'),
                          "qwen", 160, "facets", False)
    facets = list(dict.fromkeys(s.strip() for s in parse_json(raw_facets, [])
                  if isinstance(s, str) and 3 <= len(s.strip()) <= 100))
    fallback = ["affected groups", "competing goals", "implementation constraints",
                "distribution of costs and benefits", "longer-term consequences", "exceptions and alternatives"]
    facets = list(dict.fromkeys(facets + fallback))[:6]
    headings = "\n".join(f"{i}. {f}" for i, f in enumerate(facets, 1))

    def update(event, ledger, sources):
        history = "\n".join(f"{i}. {s}" for i, s in enumerate(sources, 1))
        prompt = (_prompt('adaptive-exploration-20261123', 'run.173.18').format(format(question, ''), format(headings, ''), format(json.dumps(ledger, ensure_ascii=False), ''), format(history, '')))
        raw = generate(event, prompt, "qwen", 640 if len(sources) > 1 else 200, event, False)
        return advance(raw, sources, ledger)

    index = {}
    for arm in ARMS:
        single = arm.startswith("adaptive_single")
        prefix = arm + ":"
        initial = [r["text"] for r in cell["initial"]]
        if single:
            initial = []
            for slot, p in enumerate(profiles):
                prompt = (base + _prompt('adaptive-exploration-20261123', 'run.191.33').format(format(brief(p), ''))
                          + "\n".join(initial))
                initial.append(generate(prefix + f"initial:{slot}", prompt,
                                        arm.removeprefix("adaptive_single_"), CAP, f"initial:{slot}"))
        ledger = [[] for _ in facets]
        init_event = prefix + "ledger:start" if single else "society:ledger:start"
        init_entries = update(init_event, ledger, initial)
        last_asked = [-1 for _ in facets]
        turns = []
        for t in range(TURNS):
            f = t % len(facets) if arm == "fixed_society" else min(
                range(len(facets)), key=lambda i: (len(ledger[i]), last_asked[i], i))
            last_asked[f] = t
            p = profiles[t % len(profiles)]
            family = arm.removeprefix("adaptive_single_") if single else p["family"]
            prompt = (base + _prompt('adaptive-exploration-20261123', 'run.208.29').format(format(brief(p), ''), format(json.dumps(dict(zip(facets, ledger)), ensure_ascii=False), ''), format(facets[f], '')))
            response = prefix + f"turn:{t}"
            ledger_event = prefix + f"ledger:{t}"
            answer = generate(response, prompt, family, CAP, f"turn:{t}")
            entries = update(ledger_event, ledger, [answer])
            turns.append({"facet": f, "speaker_slot": t, "entries_added": entries,
                          "response": response, "ledger_update": ledger_event})
        index[arm] = {"initial_ledger": init_event, "initial_entries": init_entries, "turns": turns}
    db.close()
    path = RUN / f"index-{shard:02d}.remote.json"
    if not path.exists():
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
