"""Score blinded, fixed pools with one local judge and preserve exact witnesses."""
from study_prompts import prompt as _prompt
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sqlite3

from run import ARMS, BASE, RUN, TURNS, parse_json, read
from core import bounds

JUDGE = Path("__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen3-14B/snapshots/40c069824f4251a91eefaf281ebe4c544efd3e18")
CATALOGUE = BASE.parent / "additional-perspectives-20261105-01/subscription-full/human-catalogue-reviewed"
CONTROLS = (
    ("full", ["I favor a levy on large firms only."], ["A levy should apply only to large firms."], ["F"]),
    ("partial", ["I favor a levy on firms."], ["A levy should apply only to large firms."], ["P"]),
    ("negation", ["I oppose levies on large firms."], ["A levy should apply only to large firms."], ["A"]),
    ("stitch", ["I favor a levy.", "Only large firms should file a special form."],
     ["A levy should apply only to large firms."], ["P"]),
    ("reported", ["One proposal is a levy on large firms only. I oppose that proposal."],
     ["A levy should apply only to large firms."], ["F"]),
)
RULES = (
    _prompt('adaptive-exploration-20261123', 'judge.25.4')
)


def valid_grades(raw, texts, expected):
    grades = {}
    duplicates = set()
    for record in parse_json(raw, []):
        if not isinstance(record, list) or len(record) != 3:
            continue
        number, grade, quote = record
        if type(number) is not int or not 1 <= number <= expected:
            continue
        if number in grades:
            duplicates.add(number)
        if grade not in ("F", "P", "A", "U") or not isinstance(quote, str):
            grade = "U"
        if grade in ("F", "P") and (len(quote.strip()) < 4 or not any(quote.strip() in t for t in texts)):
            grade = "U"
        grades[number] = grade
    return [grades.get(i, "U") if i not in duplicates else "U" for i in range(1, expected + 1)]


def run(fold):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    plan = read(RUN / "plan.remote.json")
    cell = plan["cells"][fold]
    path = RUN / f"generation-{fold:02d}.sqlite"
    index = read(RUN / f"index-{fold:02d}.remote.json")
    assert sha256(path.read_bytes()).hexdigest() == index["generation_sha256"]
    with sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True) as source:
        events = {event: json.loads(payload) for event, payload in source.execute('select id,payload from events')}
    pools = {"shared_starts": [i["text"] for i in cell["initial"]]}
    for arm in ARMS:
        if arm.startswith("adaptive_single"):
            pools[arm + ":starts"] = [events[arm + f":initial:{i}"]["text"] for i in range(10)]
        for turn in index["arms"][arm]["turns"]:
            event = turn["response"]
            pools[event] = [events[event]["text"]]
    refs = [ref["reference"] for ref in read(BASE / "graded-matching-v1/plan.remote.json")["references"]
            if ref["issue"] == cell["issue"]]
    cat = read(CATALOGUE / (cell["issue"] + ".json"))
    assert cat["issue_sha256"] == cell["issue"]
    considerations = [{"reason": g["reason"], "contextual stance": g["stance"]} for g in cat["groups"]
                      if g["axis"] == "consideration" and g["uncertainty"] == "clear"]
    assert refs and considerations
    frames = {"position": refs, "consideration": considerations}
    jobs = []
    for control, texts, targets, _ in CONTROLS:
        jobs.append((control, "control", 0, texts, targets))
    for pool, texts in pools.items():
        for axis, targets in frames.items():
            jobs.extend((pool, axis, offset, texts, targets[offset:offset + 12])
                        for offset in range(0, len(targets), 12))
    random.Random(2026112315 + fold).shuffle(jobs)

    tok = AutoTokenizer.from_pretrained(JUDGE, local_files_only=True, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(JUDGE, local_files_only=True, dtype=torch.bfloat16,
                 device_map="cuda", attn_implementation="sdpa").eval()
    results = {}
    judges = RUN / f"judgments-{fold:02d}.sqlite"
    with sqlite3.connect(judges) as db:
        db.execute("create table if not exists results (packet text primary key, result text not null)")
        for at in range(0, len(jobs), 8):
            batch = []
            for pool, axis, offset, texts, targets in jobs[at:at + 8]:
                code = json.dumps([pool, axis, offset])
                prompt = (RULES + f"\nQuestion: {cell['question'] if axis != 'control' else 'How should a proposed levy apply?'}\n"
                          + json.dumps({"contributions": texts, "targets": dict(enumerate(targets, 1))},
                                       ensure_ascii=False))
                recipe = sha256(prompt.encode()).hexdigest()
                old = db.execute('select result from results where packet=?', (code,)).fetchone()
                if old:
                    record = json.loads(old[0])
                    assert record["recipe"] == recipe
                    results[pool, axis, offset] = record["grades"]
                else:
                    batch.append((pool, axis, offset, texts, targets, code, prompt, recipe))
            if not batch:
                continue
            prompts = [tok.apply_chat_template([{"role": "user", "content": job[6]}], tokenize=False,
                       add_generation_prompt=True, enable_thinking=False) for job in batch]
            inputs = tok(prompts, padding=True, add_special_tokens=False, return_tensors="pt").to("cuda")
            with torch.inference_mode():
                tokens = model.generate(**inputs, do_sample=False, max_new_tokens=360,
                                         pad_token_id=tok.pad_token_id)
            outputs = tok.batch_decode(tokens[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
            for (pool, axis, offset, texts, targets, code, _, recipe), raw in zip(batch, outputs):
                grades = valid_grades(raw, texts, len(targets))
                result = {"recipe": recipe, "raw": raw, "grades": grades}
                db.execute("insert into results values (?,?)", (code, json.dumps(result)))
                results[pool, axis, offset] = grades
            db.commit()
    controls = {control: results[control, "control", 0] == expected for control, _, _, expected in CONTROLS}
    summary = {}
    for pool in pools:
        summary[pool] = {axis: sum((results[pool, axis, i] for i in range(0, len(targets), 12)), [])
                         for axis, targets in frames.items()}

    def tokens(records):
        return tuple(sum(r[field] for r in records) for field in ("input_tokens", "output_tokens"))

    start_costs = {}
    step_costs = {}
    for arm in ARMS:
        starts = ([events[arm + f":initial:{i}"] for i in range(10)] if arm.startswith("adaptive_single")
                  else cell["initial"])
        start_costs[arm] = tokens(starts + [events["facets"], events[index["arms"][arm]["initial_ledger"]]])
        step_costs[arm] = [tokens([events[t["response"]], events[t["ledger_update"]]])
                           for t in index["arms"][arm]["turns"]]
    cap = min(sum(start_costs[a]) + sum(map(sum, step_costs[a])) for a in ARMS)
    arms = {}
    for arm in ARMS:
        states = []
        expenditure = start_costs[arm]
        start_pool = arm + ":starts" if arm.startswith("adaptive_single") else "shared_starts"
        pools_used = [start_pool]
        first_costs = {"startup_total_tokens": sum(expenditure)}
        for step in range(TURNS + 1):
            values = {}
            for axis, targets in frames.items():
                initial = summary[start_pool][axis]
                columns = list(zip(*(summary[p][axis] for p in pools_used)))
                for label, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
                    total = [sum(any(g in accepted | allowed for g in col) for col in columns)
                             for allowed in (set(), {"U"})]
                    new = [sum(first not in accepted | {"U"} and any(g in accepted for g in col[1:])
                               for first, col in zip(initial, columns)),
                           sum(first not in accepted and any(g in accepted | {"U"} for g in col[1:])
                               for first, col in zip(initial, columns))]
                    values[f"{axis}_{label}"] = {"cumulative": total, "new": new, "denominator": len(targets)}
            states.append(dict(turns=step, used=sum(expenditure), input_tokens=expenditure[0],
                               output_tokens=expenditure[1], metrics=values))
            if step < TURNS:
                expenditure = tuple(a + b for a, b in zip(expenditure, step_costs[arm][step]))
                pools_used.append(arm + f":turn:{step}")
        eligible = [s for s in states if s["used"] <= cap]
        arms[arm] = {**first_costs, "full_schedule": states[-1],
                     "common_token_cap": eligible[-1] if eligible else None,
                     "ledger_entries_added": [t["entries_added"] for t in index["arms"][arm]["turns"]],
                     "initial_ledger_entries": index["arms"][arm]["initial_entries"],
                     "facets_visited": len(set(t["facet"] for t in index["arms"][arm]["turns"]))}
    contrasts = {}
    for mode in ("full_schedule", "common_token_cap"):
        for comparator in (a for a in ARMS if a != "adaptive_society"):
            left, right = "adaptive_society", comparator
            if arms[left][mode] is None or arms[right][mode] is None:
                continue
            groups = []
            for arm in (left, right):
                start = arm + ":starts" if arm.startswith("adaptive_single") else "shared_starts"
                stop = arms[arm][mode]["turns"]
                groups.extend([[start] + [arm + f":turn:{i}" for i in range(stop)], [start]])
            measures = {}
            for axis, targets in frames.items():
                ids = range(len(targets))
                for label, accepted in (("full", {"F"}), ("full_or_partial", {"F", "P"})):
                    bank = {p: ({i for i in ids if g[i] in accepted},
                                {i for i in ids if g[i] in accepted | {"U"}})
                            for p, result in summary.items() for g in [result[axis]]}
                    measures[f"{axis}_{label}"] = {
                        "cumulative": bounds(bank, groups, ids, lambda a, i, b, j: a-b),
                        "new": bounds(bank, groups, ids, lambda a, i, b, j: (a-i)-(b-j)),
                        "denominator": len(targets),
                    }
            contrasts.setdefault(mode, {})[comparator] = measures
    out = {"fold": fold, "matched_token_cap": cap, "arms": arms, "contrasts": contrasts,
           "controls": controls, "judge": "Qwen3-14B", "judge_revision": JUDGE.name,
           "decisions": dict(Counter(g for p in summary.values() for axis in p.values() for g in axis)),
           "considerations": "clear reviewed catalogue, separate typed reason axis",
           "reserved_questions_opened": False}
    (RUN / _prompt('adaptive-exploration-20261123', 'judge.208.11').format(format(fold, '02d'))).write_text(json.dumps(out, indent=2))
    print(json.dumps({"fold": fold, "controls": controls, "packets": len(jobs)}))


if __name__ == "__main__":
    assert os.environ.get("SLURM_JOB_ID")
    import sys
    run(int(sys.argv[1]))
