"""Freeze and execute the five-question, paired targeted-exchange study."""
from study_prompts import prompt as _prompt
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
SOURCE = BASE / "claude-brainstorming-20261127-v1"
CANDIDATES = BASE / "replay-v3-replications-v1" / "persona-manifest.json"
CENSUS = BASE / "rq-development-closure-v1" / "single-case-census-v1" / "plan.remote.json"
PLAN = ROOT / "plan.remote.json"
MODEL = "claude-sonnet-5-5"
STAGE = ROOT.name
CAP = 63.0
SEED = 2026112707
ARMS = ("random_private", "random_exchange", "selected_private", "selected_exchange")
STOP = set("about after again against also among been before being because beyond could from have into might model people should since should some that their them then there these they this those through under very were what when where which while will with would".split())
spec = importlib.util.spec_from_file_location("prior_provider", SOURCE / "run.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


def words(text):
    return [w for w in re.findall(r"[a-z][a-z-]{3,}", text.lower()) if w not in STOP]


def features(text):
    terms = words(text)
    return set(terms) | {a + " " + b for a, b in zip(terms, terms[1:])}


def id_key(issue, candidate):
    return prior.digest({"stage": "initial", "issue": issue, "candidate": candidate,
                         "selector": None, "condition": None})


def archive(fold, rep):
    root = SOURCE / "generations"
    values = [prior.read(root / f"main-{MODEL}-{fold}-{rep}-independent-{slot:02d}.json")
              for slot in range(10)]
    assert all(x["model"] == MODEL and x["text"].strip() and x["thinking_tokens"] == 0 for x in values)
    return values


def total(row):
    return row["usage"]["input_tokens"] + row["usage"]["output_tokens"]


def rosters(cell, profiles, cells, past, seed_names):
    # Use no evaluated-question text when selecting speakers.
    eligible = [p for p in profiles if p["role"] not in seed_names]
    ids = {p["candidate_id"]: p for p in eligible}
    vocab, weight = {}, {}
    initial_ids = [next(p["candidate_id"] for p in profiles if p["role"] == role)
                   for role in seed_names]
    for c in cells:
        if c["fold"] == cell["fold"]:
            continue
        issue = c["issue"]
        terms = {p["candidate_id"]: features(past[issue, p["candidate_id"]]) for p in profiles}
        frequency = Counter(t for items in terms.values() for t in items)
        for i, fs in terms.items():
            prioritized = sorted(fs, key=lambda t: (-math.log(len(profiles) / frequency[t]), len(t.split()), t))[:40]
            vocab.setdefault(i, set()).update((issue, t) for t in prioritized)
        weight.update({(issue, t): math.log(len(profiles) / count) for t, count in frequency.items()})
    covered = set().union(*(vocab[i] for i in initial_ids))
    available = sorted(ids)
    selected = []
    for _ in range(5):
        winner = min(available, key=lambda i: (-sum(weight[x] for x in sorted(vocab[i] - covered)), i))
        selected.append(ids[winner])
        covered.update(vocab[winner])
        available.remove(winner)
    return selected, eligible


def peer_note(text):
    # An exact excerpt from the peer, with no new claims written by a moderator.
    sentence = next((s for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip())
                     if len(s)>=55 and len(words(s))>=6), text.strip())
    return sentence[:175].rsplit(" ", 1)[0] if len(sentence) > 175 else sentence


def handoffs(sources, roster):
    notes = [peer_note(x["text"]) for x in sources[:5]]
    order = []
    remaining = list(range(5))
    for agent in roster:
        own = features(agent["role"] + " " + agent["standpoint_brief"])
        peer = min(remaining, key=lambda i: (len(own & features(notes[i])), i))
        order.append({"source_slot": peer, "excerpt": notes[peer]})
        remaining.remove(peer)
    assert len({x["source_slot"] for x in order}) == 5
    return order


def freeze():
    original = prior.read(SOURCE / "plan.remote.json")
    assert not original["reserved_questions_opened"] and not original["references_visible_to_generation"]
    profiles = [p for p in prior.read(CANDIDATES)["candidates"] if p["family"] == "qwen"]
    census = prior.read(CENSUS)
    tasks = {x["task_id"]: x["public"]["source"] for x in census["tasks"]}
    cells = original["main"]
    prior_pool = {(q["issue"], p["candidate_id"]): census["sources"][id_key(q["issue"], p["candidate_id"])]
                  for q in cells for p in profiles}
    past = {k: tasks[v["task_id"]] for k, v in prior_pool.items()}
    assert len(cells) == 5 and len(profiles) == 16 and len(past) == 80
    prepared = []
    for cell in cells:
        starts = {p["role"] for p in cell["profiles"][:5]}
        selected, population = rosters(cell, profiles, cells, past, starts)
        assert len(population) == 11 and all(p["role"] not in starts for p in selected)
        for rep in (1, 2):
            baseline = archive(cell["fold"], rep)
            random_roles = random.Random(SEED + cell["fold"]*100 + rep).sample(population, 5)
            # Keep response ordering independent of the order in which selection found them.
            given = {key: sorted(value, key=lambda x: x["role"])
                     for key, value in (("random", random_roles), ("selected", selected))}
            prepared.append({"fold": cell["fold"], "issue": cell["issue"], "question": cell["question"],
                             "rep": rep, "start_tokens": sum(map(total, baseline[:5])),
                             "base_tokens": sum(map(total, baseline)),
                             "slot_budgets": [total(x) for x in baseline[5:]], "rosters": given,
                             "handoff": {k: handoffs(baseline, r) for k, r in given.items()},
                             "baseline_receipts": [x["recipe"] for x in baseline]})
    plan = {"development_questions": 5, "repetitions": 2, "model": MODEL, "cells": prepared,
            "arms": ARMS, "reserved_questions_opened": False,
            "seed": SEED, "minimum_effect_pp": 2,
            "selection_calibration_tokens": sum(v["input_tokens"]+v["output_tokens"] for v in prior_pool.values()),
            "main_contrasts": [("selected_exchange","ten_independent"),("selected_exchange","selected_private"),
                               ("selected_exchange","random_exchange"),("selected_private","random_private"),
                               ("random_exchange","random_private")],
            "code_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}
    if PLAN.exists():
        assert prior.digest(prior.read(PLAN)) == prior.digest(plan)
    else:
        prior.write(PLAN, plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(json.dumps({"paired_question_runs": len(prepared), "new_calls": len(prepared)*len(ARMS)*5,
                      "calibration_records_reused": len(past), "holdout_opened": False}))


def instruction(cell, roster, slot, exchange):
    p = cell["rosters"][roster][slot]
    prompt = (_prompt('targeted-exchange-20261127', 'run.151.14').format(format(cell['question'], ''), format(p['role'], ''), format(p['initial_display_name'], ''), format(p['standpoint_brief'], '')))
    if exchange:
        excerpt = json.dumps(cell["handoff"][roster][slot]["excerpt"], ensure_ascii=False)
        prompt += _prompt('targeted-exchange-20261127', 'run.159.18')+excerpt
    return prompt


def generate():
    plan = prior.read(PLAN)
    assert plan["code_sha256"] == sha256(Path(__file__).read_bytes()).hexdigest()
    prior.ROOT, prior.STAGE, prior.AUTHORIZED_CAP = ROOT, STAGE, CAP
    provider = prior.Provider()

    def group(cell, arm):
        roster, treatment = arm.split("_")
        spent = cell["start_tokens"]
        for slot, budget in enumerate(cell["slot_budgets"]):
            prompt = instruction(cell, roster, slot, treatment == "exchange")
            probe = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                     "thinking": {"type": "between_tools"}}
            counted = provider.post("messages/count_tokens", probe)["input_tokens"]
            allowance = budget-counted-8
            assert allowance > 0, (cell["fold"], arm, slot, allowance)
            row = provider.call("main", cell["fold"], cell["rep"], arm, slot, MODEL, prompt, allowance)
            assert row["text"].strip() and row["thinking_tokens"] == 0
            assert total(row) <= budget
            spent += total(row)
        assert spent <= cell["base_tokens"]
        return {"fold": cell["fold"], "rep": cell["rep"], "arm": arm, "tokens": spent,
                "ceiling": cell["base_tokens"]}

    with ThreadPoolExecutor(max_workers=10) as pool:
        for row in pool.map(lambda c: group(*c), [(c,a) for c in plan["cells"] for a in ARMS]):
            print(json.dumps(row), flush=True)
    assert len(list((ROOT/"generations").glob("*.json"))) == 200


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
