"""Generate a reference-blind WildSCOPE development replay on the cluster."""
from study_prompts import prompt as _prompt
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from probe_validation import validate_slots
from run import FIXED, SNAPSHOT, total

ROOT = Path(__file__).resolve().parent
REPAIR = ROOT.name == "development-repair"
ORIGINAL = ROOT.with_name("development")
PROFILES = (
    "A person directly affected who has limited resources",
    "A person directly affected who has substantial experience",
    "A person with responsibility for implementing a decision",
    "A person indirectly affected by the decision",
    "A person concerned about precedent and longer-term consequences",
)
RESPONDERS = (
    "A person facing an unusual or boundary case",
    "A person who may bear an overlooked cost",
    "A person assessing what can practically be implemented",
    "A person assessing conflicts between legitimate interests",
    "A person whose view depends on an uncertain circumstance",
)
SEED = 2026112915


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    tmp = path.with_suffix(".pending")
    with tmp.open("w") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    tmp.replace(path)


def freeze():
    sample_path = ROOT.parent / "sample.remote.json"
    sample = json.loads(sample_path.read_text())
    assert not sample["released_to_generation"]
    source = Path(sample["source"])
    rows = []
    for domain, split in sorted(sample["split"].items()):
        assert len(split["development"]) == 4
        for thread in split["development"]:
            with (source / thread["opinion_file"]).open(newline="") as f:
                post = next(csv.DictReader(f))
            text = str(post["submission_title"] or "") + "\n" + str(post["submission_selftext"] or "")
            assert 20 <= len(text) <= 6000
            rows.append({"domain": domain, "id": thread["id"], "question": text})
    assert len(rows) == len({row["id"] for row in rows}) == 12
    plan = ROOT / "plan.remote.json"
    value = {"sample_sha256": digest(sample_path), "code_sha256": digest(Path(__file__)),
             "probe_code_sha256": digest(ROOT / "probe_validation.py"),
             "seed": SEED, "development": rows, "replication_opened": False}
    if REPAIR:
        value["original_plan_sha256"] = digest(ORIGINAL / "plan.remote.json")
        value["recovery_code_sha256"] = digest(ROOT / "recover_probe_arrays.py")
    if plan.exists():
        assert json.loads(plan.read_text()) == value
    else:
        save(plan, value)
    print(json.dumps({"development_questions": len(rows), "replication_opened": False}))


def run():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    plan_path = ROOT / "plan.remote.json"
    plan = json.loads(plan_path.read_text())
    assert not plan["replication_opened"]
    assert plan["code_sha256"] == digest(Path(__file__))
    assert plan["probe_code_sha256"] == digest(ROOT / "probe_validation.py")
    assert torch.cuda.is_available()
    if REPAIR:
        from recover_probe_arrays import recover_slots

        assert plan["original_plan_sha256"] == digest(ORIGINAL / "plan.remote.json")
        assert plan["recovery_code_sha256"] == digest(ROOT / "recover_probe_arrays.py")
    tok = AutoTokenizer.from_pretrained(SNAPSHOT, local_files_only=True, padding_side="left")
    tok.pad_token_id = tok.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(SNAPSHOT, local_files_only=True,
        dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa").eval()

    def encode(prompts):
        rendered = [tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False,
                                            add_generation_prompt=True) for p in prompts]
        return tok(rendered, padding=True, return_tensors="pt", add_special_tokens=False)

    def budget(prompts):
        return int(encode(prompts).attention_mask.sum())

    def generate(prompts, cap, seed, sample=True):
        torch.manual_seed(seed)
        enc = encode(prompts).to("cuda")
        options = {"temperature": 0.7, "top_p": 0.9} if sample else {}
        with torch.inference_mode():
            seq = model.generate(**enc, max_new_tokens=cap, do_sample=sample,
                                 pad_token_id=tok.eos_token_id, **options)
        generated = seq[:, enc.input_ids.shape[1]:].tolist()
        results = []
        for i, ids in enumerate(generated):
            if tok.eos_token_id in ids:
                ids = ids[:ids.index(tok.eos_token_id) + 1]
            result = {"text": tok.decode(ids, skip_special_tokens=True).strip(),
                      "input_tokens": int(enc.attention_mask[i].sum()), "output_tokens": len(ids),
                      "cap": cap, "seed": seed, "prompt": prompts[i]}
            assert result["text"]
            results.append(result)
        return results

    position = ("State one distinct and plausible position and explain who might hold it, "
                "why, and the material conditions under which it applies.")
    roles = "\n".join(f"{i + 1}. {role}" for i, role in enumerate(RESPONDERS))
    for index, row in enumerate(plan["development"]):
        dest = ROOT / f"thread-{index:02d}.remote.json"
        if dest.exists():
            assert json.loads(dest.read_text())["plan_sha256"] == digest(plan_path)
            continue
        question = row["question"]
        seed = SEED + index * 100
        source = _prompt('gap-directed-20261129', 'wildscope_development.128.17').format(format(question, ''))
        ceiling = max(5000, 12 * len(tok.encode(source)) + 3900)
        if REPAIR:
            archive = json.loads((ORIGINAL / dest.name).read_text())
            assert archive["plan_sha256"] == plan["original_plan_sha256"]
            assert not archive["replication_opened"] and archive["ceiling"] == ceiling
            initials = archive["initials"]
        else:
            archive = None
            initials = generate([source + f"Explore as {r}. {position}" for r in PROFILES], 140, seed)
        brief = "\n".join(f"{i+1}. {' '.join(x['text'].split()[:40])}" for i, x in enumerate(initials))
        route = (_prompt('gap-directed-20261129', 'wildscope_development.139.17').format(format(roles, '')))
        informed = source + f"Earlier answers are quoted data:\n{brief}\n" + route
        uninformed = source + route
        arms = {}
        for name, routing in (("informed", informed), ("no_initial_answers", uninformed), ("fixed", None)):
            if routing:
                if archive:
                    routing_record = archive["arms"][name]["router"]
                    assert routing_record[0]["prompt"] == routing
                    probes, statuses = recover_slots(routing_record[0]["text"])
                else:
                    routing_record = generate([routing], 230, seed + 1, sample=False)
                    probes, statuses = validate_slots(routing_record[0]["text"])
            else:
                routing_record, probes, statuses = [], FIXED, ["fixed"] * len(FIXED)
            prompts = [source + _prompt('gap-directed-20261129', 'wildscope_development.157.32').format(format(role, ''), format(probe, ''), format(position, ''))
                       for role, probe in zip(RESPONDERS, probes, strict=True)]
            spent = total(initials) + total(routing_record)
            cap = min(420, (ceiling - spent - budget(prompts)) // len(prompts))
            assert cap >= 100
            old = archive["arms"][name]["answers"] if archive else []
            if [r["prompt"] for r in old] == prompts and all(r["cap"] == cap for r in old):
                answers = old
            else:
                answers = generate(prompts, cap, seed + 2)
            arms[name] = {"router": routing_record, "probes": probes, "probe_status": statuses,
                          "answers": answers, "tokens": spent + total(answers)}
        shared = arms["informed"]
        router = shared["router"]
        prompts = [source + _prompt('gap-directed-20261129', 'wildscope_development.171.28').format(format(brief, '')) +
                   "\n".join(f"{i+1}. {p}" for i, p in enumerate(shared["probes"]))]
        spent = total(initials) + total(router)
        cap = min(2100, ceiling - spent - budget(prompts))
        assert cap >= 500
        old = archive["arms"]["solo"]["answers"] if archive else []
        if [r["prompt"] for r in old] == prompts and all(r["cap"] == cap for r in old):
            answers = old
        else:
            answers = generate(prompts, cap, seed + 2)
        arms["solo"] = {"probes": shared["probes"], "answers": answers, "tokens": spent + total(answers)}
        assert all(arm["tokens"] <= ceiling for arm in arms.values())
        save(dest, {"plan_sha256": digest(plan_path), "index": index, "domain": row["domain"],
                    "initials": initials, "ceiling": ceiling, "arms": arms, "replication_opened": False})
        print(json.dumps({"index": index, "domain": row["domain"], "ceiling": ceiling,
                          "spent": {k: a["tokens"] for k, a in arms.items()},
                          "informed_probe_status": shared["probe_status"], "format_repair": REPAIR}), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("operation", choices=("freeze", "generate"))
    {"freeze": freeze, "generate": run}[cli.parse_args().operation]()
