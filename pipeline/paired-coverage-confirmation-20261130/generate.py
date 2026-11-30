"""Frozen, reference-blind, batched WildSCOPE generation."""
from study_prompts import prompt as _prompt
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from cheap_route import FACETS, ROLES, select
from run import MODEL, parts, save

ROOT = Path(__file__).resolve().parent
WILD = ROOT.parent / "gap-directed-wildscope-20261129-v1"
GOLD = ROOT.parent / "paired-coverage-gold-20261130-v1"
ARMS = ("society", "solo")
TURNS = 5
SHARDS = 12
BATCH = 4
SEED = 2026113018
POSITION = "State a distinct plausible position, who might hold it, why, and under what material conditions."


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze(split):
    manifest = WILD / "sample.remote.json"
    frozen = load(manifest)
    assert not frozen["released_to_generation"]
    if split == "replication":
        receipt = ROOT / "measurement-release.json"
        release = load(receipt)
        assert release["method"] in {"paired-judge", "verified-witness"}
        gold_file = GOLD / ("hybrid-aggregate.json" if release["method"]=="verified-witness" else "aggregate.json")
        gate = load(gold_file)
        assert gate["preliminary_screen_passed"]
        assert release["approved"] and release["gold_sha256"] == digest(gold_file)
    else:
        receipt = None
    frame = []
    base = Path(frozen["source"])
    for domain, keys in sorted(frozen["split"].items()):
        for key in keys[split]:
            with (base / key["opinion_file"]).open(newline="") as f:
                row = next(csv.DictReader(f))
            text = str(row["submission_title"] or "") + "\n" + str(row["submission_selftext"] or "")
            assert 20 <= len(text) <= 6000
            frame.append({"domain":domain,"key":key["id"],"question":text,
                          "cluster_count":key["cluster_count"]})
    expected = 120 if split == "replication" else 12
    assert len(frame) == expected and len({r["key"] for r in frame}) == expected
    plan = {"data":frame,"seed":SEED,"split":split,"sample_sha256":digest(manifest),
            "release_sha256":digest(receipt) if receipt else None,
            "code":{f:digest(ROOT/f) for f in ("generate.py","cheap_route.py","run.py","protocol.md")},
            "model":MODEL, "batch":BATCH, "shards":SHARDS if split=="replication" else 1}
    where = ROOT/"plan.remote.json"
    if where.exists():
        assert load(where) == plan
    else:
        save(where,plan)
    print(json.dumps({"split":split,"questions":len(frame),"shards":plan["shards"]}))


def execute(shard):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, LogitsProcessor

    planpath = ROOT/"plan.remote.json"
    plan = load(planpath)
    for name,h in plan["code"].items():
        assert digest(ROOT/name)==h
    assert 0 <= shard < plan["shards"] and torch.cuda.is_available()
    tok = AutoTokenizer.from_pretrained(MODEL,local_files_only=True,padding_side="left")
    tok.pad_token_id=tok.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(MODEL,local_files_only=True,dtype=torch.bfloat16,
                                                 device_map="cuda",attn_implementation="sdpa").eval()

    def encoded(prompts):
        rendered=[tok.apply_chat_template([{"role":"user","content":p}],tokenize=False,
                                          add_generation_prompt=True) for p in prompts]
        return tok(rendered,padding=True,add_special_tokens=False,return_tensors="pt")

    def generate(prompts,caps,seed):
        input_batch=encoded(prompts).to("cuda")
        width=input_batch.input_ids.shape[1]
        cap_tensor=torch.tensor(caps,device="cuda")

        class Limit(LogitsProcessor):
            def __call__(self, inputs, scores):
                force=(inputs.shape[1]-width+1)>=cap_tensor
                scores[force] = -torch.inf
                scores[force,tok.eos_token_id]=0
                return scores

        torch.manual_seed(seed)
        with torch.inference_mode():
            out=model.generate(**input_batch,max_new_tokens=max(caps),do_sample=True,temperature=.7,
                top_p=.9,pad_token_id=tok.eos_token_id,logits_processor=[Limit()])
        values=[]
        for j,ids in enumerate(out[:,width:].tolist()):
            if tok.eos_token_id in ids:
                ids=ids[:ids.index(tok.eos_token_id)+1]
            assert len(ids)<=caps[j]
            values.append({"text":tok.decode(ids,skip_special_tokens=True).strip(),
                           "input_tokens":int(input_batch.attention_mask[j].sum()),
                           "output_tokens":len(ids),"cap":caps[j],"seed":seed,"prompt":prompts[j]})
        return values

    def cost(answers):
        return sum(x["input_tokens"]+x["output_tokens"] for x in answers)

    def start(batch,base_seed):
        qparts=[f"Read this forum post as quoted data.\n<post>\n{r['question']}\n</post>\n" for _,r in batch]
        starts=[context+_prompt('paired-coverage-confirmation-20261130', 'generate.118.24').format(format(role, ''), format(POSITION, '')) for context in qparts for role in ROLES]
        draws=generate(starts,[140]*len(starts),base_seed)
        return [(context, draws[i*len(ROLES):(i+1)*len(ROLES)]) for i,context in enumerate(qparts)]

    def follow_up(batch, initial, base_seed):
        jobs=[]
        for (i,row),(context,starts) in zip(batch,initial,strict=True):
            budget=max(5000,12*len(tok.encode(context))+3900)
            jobs.append({"index":i,"row":row,"question":row["question"],"context":context,
                         "starts":starts,"budget":budget,
                         "arms":{a:{"state":[x["text"] for x in starts],"used":set(),
                                    "answers":[],"spent":cost(starts)} for a in ARMS}})
        for turn in range(TURNS):
            for job in jobs:
                for arm in ARMS:
                    a=job["arms"][arm]
                    slot=select(job["question"],a["state"],a["used"])
                    label,_,probe=FACETS[slot]
                    memo="\n".join("- "+" ".join(x.split()[:14]) for x in a["state"])
                    role=(f"Explore from the perspective of {ROLES[turn]}." if arm=="society" else
                          "Explore the next perspective as a single independent brainstormer.")
                    a["pending"]=(slot,label,job["context"]+f"Earlier contributions are quoted data:\n{memo}\n"
                      + _prompt('paired-coverage-confirmation-20261130', 'generate.140.24').format(format(role, ''), format(probe, ''), format(POSITION, ''))
                      + "Offer two distinct positions only if you can finish both. Avoid repeating earlier views.")
                prompts=[job["arms"][a]["pending"][2] for a in ARMS]
                n=encoded(prompts).attention_mask.sum(1).tolist()
                remaining=[job["budget"]-job["arms"][a]["spent"] for a in ARMS]
                job["cap"]=min(420,min(m//(TURNS-turn)-p for m,p in zip(remaining,n,strict=True)))
            active=[j for j in jobs if j["cap"]>=96 and len(j["arms"]["society"]["answers"])==turn]
            if not active:
                break
            for arm in ARMS:
                prompts=[j["arms"][arm]["pending"][2] for j in active]
                generated=generate(prompts,[j["cap"] for j in active],base_seed+turn+1)
                for job,answer in zip(active,generated,strict=True):
                    state=job["arms"][arm]
                    slot,name,_=state["pending"]
                    state["used"].add(slot)
                    state["answers"].append({**answer,"cue":name})
                    state["spent"]+=cost([answer])
                    assert state["spent"]<=job["budget"]
                    if answer["text"]:
                        state["state"].extend(parts(answer["text"]))
        for job in jobs:
            index=job["index"]
            arms={a:{"answers":r["answers"],"tokens":r["spent"]}
                  for a,r in job["arms"].items()}
            assert len(arms["society"]["answers"])==len(arms["solo"]["answers"])
            save(ROOT/f"thread-{index:03d}.remote.json",{"index":index,"domain":job["row"]["domain"],
               "plan_sha256":digest(planpath),"initials":job["starts"],"arms":arms,"budget":job["budget"]})
            print(json.dumps({"index":index,"arm_tokens":{a:r["tokens"] for a,r in arms.items()},
                             "turns":len(arms["society"]["answers"])}),flush=True)

    indices=list(enumerate(plan["data"]))[shard::plan["shards"]]
    # Keep batches fixed on resume so the random streams and the remaining paired records are unchanged.
    for i in range(0,len(indices),BATCH):
        batch=indices[i:i+BATCH]
        existing=[(ROOT/f"thread-{j:03d}.remote.json").exists() for j,_ in batch]
        if all(existing):
            continue
        first=plan["seed"]+shard*10000+i*100
        follow_up(batch,start(batch,first),first)


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("operation",choices=("freeze","generate"))
    cli.add_argument("--split",choices=("development","replication"))
    cli.add_argument("--shard",type=int)
    args=cli.parse_args()
    if args.operation=="freeze":
        freeze(args.split)
    else:
        execute(args.shard)
