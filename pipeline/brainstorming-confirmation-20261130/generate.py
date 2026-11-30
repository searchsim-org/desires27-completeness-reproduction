"""Freeze and generate the three-armed, matched-brief comparison."""
from study_prompts import prompt as _prompt
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent/"gap-directed-wildscope-20261129-v1"
BRIEFS = ROOT.parent/"topic-coverage-20261123-v1"/"plan.remote.json"
CACHE = Path("__COMPLETENESS_MODEL_CACHE__")
PINS = {
    "qwen": ("models--Qwen--Qwen2.5-7B-Instruct", "a09a35458c702b33eeacc393d103063234e8bc28"),
    "mistral": ("models--mistralai--Mistral-7B-Instruct-v0.3", "c170c708c41dac9275d15a8fff4eca08d52bab71"),
}
SEED = 2026113033
PER_DOMAIN = 20
SHARDS_PER_MODEL = 6
BATCH = 4
CAP = 256
ARMS = ("independent","sequential","single")
COMPARATORS = ("sequential","single")


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(value,ensure_ascii=False))
    tmp.replace(path)


def freeze():
    old_file = SOURCE/"sample.remote.json"
    old = load(old_file)
    root = Path(old["source"])
    previous = {r["id"] for split in old["split"].values() for group in split.values() for r in group}
    excluded = previous | set(old["excluded_old_pilot"])
    assert len(previous)==132
    bank = load(BRIEFS)
    briefs = {}
    for family in PINS:
        cell = next(c for c in bank["cells"] if c["family"]==family)
        briefs[family] = [_prompt("brainstorming-confirmation-20261130", "profile").format(
                              role=p["role"], name=p["initial_display_name"], brief=p["standpoint_brief"])
                           for p in cell["profiles"]]
        assert len(briefs[family])==10
    data=[]
    for domain in sorted(old["split"]):
        pool=sorted((root/domain/"opinions").glob("*.csv"),
                    key=lambda p:sha256(f"{SEED}/{domain}/{p.stem}".encode()).digest())
        chosen=[]
        for path in pool:
            if path.stem in excluded:
                continue
            ref=root/domain/"clustersummaries"/f"{path.stem}_clusters.json"
            if not ref.exists():
                continue
            clusters=load(ref)
            if not 2<=len(clusters)<=80 or len({str(c["id"]) for c in clusters})!=len(clusters):
                continue
            if any(not c.get("summary") for c in clusters):
                continue
            with path.open(newline="") as f:
                first=next(csv.DictReader(f))
            q=str(first["submission_title"] or "")+"\n"+str(first["submission_selftext"] or "")
            if not 20<=len(q)<=6000:
                continue
            chosen.append({"domain":domain,"key":path.stem,"question":q,"reference_file":str(ref),
                           "reference_sha256":digest(ref),"reference_count":len(clusters)})
            if len(chosen)==PER_DOMAIN:
                break
        assert len(chosen)==PER_DOMAIN
        data.extend(chosen)
    plan={"data":data,"briefs":briefs,"pins":PINS,"excluded_previous":len(excluded),
          "hashes":{f:digest(ROOT/f) for f in ("generate.py","protocol.md")},
          "source_briefs_sha256":digest(BRIEFS),"previous_split_sha256":digest(old_file),"seed":SEED,
          "reserve_overton_opened":False,"reference_text_in_prompts":False}
    path=ROOT/"plan.remote.json"
    if path.exists():
        assert load(path)==json.loads(json.dumps(plan))
    else:
        save(path,plan)
    print(json.dumps({"threads":len(data),"families":len(briefs),"arms":len(ARMS),
                      "prior_threads_excluded":len(excluded),"plan_sha":digest(path)}))


def run(shard):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, LogitsProcessor

    config=ROOT/"plan.remote.json"
    plan=load(config)
    assert all(digest(ROOT/f)==h for f,h in plan["hashes"].items())
    assert not plan["reference_text_in_prompts"] and not plan["reserve_overton_opened"]
    family=list(PINS)[shard//SHARDS_PER_MODEL]
    branch=shard%SHARDS_PER_MODEL
    path=CACHE/PINS[family][0]/"snapshots"/PINS[family][1]
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,padding_side="left")
    tok.pad_token_id=tok.eos_token_id
    model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,dtype=torch.bfloat16,
                                               device_map="cuda",attn_implementation="sdpa").eval()
    briefs=plan["briefs"][family]
    special=set(tok.all_special_ids)
    eos=model.generation_config.eos_token_id
    stop=set(eos if isinstance(eos,list) else [eos])|{tok.eos_token_id}

    def generate(prompts,cap,seed):
        rendered=[tok.apply_chat_template([{"role":"user","content":p}],tokenize=False,
                                           add_generation_prompt=True) for p in prompts]
        inputs=tok(rendered,padding=True,add_special_tokens=False,return_tensors="pt").to("cuda")
        width=inputs.input_ids.shape[1]
        assert width+cap<=8192
        torch.manual_seed(seed)
        with torch.inference_mode():
            outputs=model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,
                                   pad_token_id=tok.eos_token_id)
        out=[]
        for i,seq in enumerate(outputs[:,width:].tolist()):
            index=next((j for j,id in enumerate(seq) if id in stop),None)
            raw=seq[:index+1] if index is not None else seq
            visible=[t for t in raw if t not in special]
            t=tok.decode(visible,skip_special_tokens=False).strip()
            assert t
            out.append({"text":t,"input_tokens":int(inputs.attention_mask[i].sum()),"output_tokens":len(raw),
                        "visible_token_ids":visible,"prompt":prompts[i]})
        return out

    def exposures(events,width):
        left=width
        retained=[]
        for e in events:
            if not left:
                break
            tokens=e["visible_token_ids"][:left]
            assert tokens
            used=len(tokens)
            left-=used
            terminal_cost=e["output_tokens"] if used==len(e["visible_token_ids"]) else used
            retained.append({"text":tok.decode(tokens,skip_special_tokens=False).strip(),
                             "visible_tokens":used,"input_tokens":e["input_tokens"],
                             "charged_output_tokens":terminal_cost})
        assert left==0 and all(r["text"] for r in retained)
        return retained

    indices=list(enumerate(plan["data"]))[branch::SHARDS_PER_MODEL]
    for batch_index in range(0,len(indices),BATCH):
        batch=indices[batch_index:batch_index+BATCH]
        paths=[ROOT/f"{family}-thread-{i:03d}.remote.json" for i,_ in batch]
        if all(p.exists() for p in paths):
            assert all(load(p)["plan_sha256"]==digest(config) for p in paths)
            continue
        base=SEED+shard*10000+batch_index*100
        statement=[_prompt('brainstorming-confirmation-20261130', 'question').format(format(r['question'], '')) for _,r in batch]
        one=generate([s+_prompt('brainstorming-confirmation-20261130', 'single_call')+"\n\n".join(briefs) for s in statement],10*CAP,base)
        cells=[{"independent":[],"sequential":[],"single":[o]} for o in one]
        for turn,brief in enumerate(briefs):
            independent=generate([s+"\n"+brief for s in statement],CAP,base+1+turn)
            seq=generate([s+_prompt('brainstorming-confirmation-20261130', 'sequential')+brief+
                          _prompt("brainstorming-confirmation-20261130", "history")+
                          "\n".join(o["text"] for o in c["sequential"]) for s,c in zip(statement,cells,strict=True)],
                         CAP,base+1+turn)
            for c,a,b in zip(cells,independent,seq,strict=True):
                c["independent"].append(a)
                c["sequential"].append(b)
        for (i,row),dest,arms in zip(batch,paths,cells,strict=True):
            used={a:sum(len(x["visible_token_ids"]) for x in arms[a]) for a in ARMS}
            contrasts={}
            for b in COMPARATORS:
                n=min(used["independent"],used[b])
                contrasts[b]={"matched_visible_tokens":n,
                              "inputs":{a:exposures(arms[a],n) for a in ("independent",b)}}
            costs={a:{"input":sum(x["input_tokens"] for x in arms[a]),
                      "output":sum(x["output_tokens"] for x in arms[a]),"visible":used[a]} for a in ARMS}
            save(dest,{"index":i,"domain":row["domain"],"family":family,"arms":arms,"contrasts":contrasts,
                       "full_costs":costs,"plan_sha256":digest(config)})
            print(json.dumps({"index":i,"family":family,"matched_generated":{b:r["matched_visible_tokens"]
                             for b,r in contrasts.items()}}),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("freeze","run"))
    parser.add_argument("--shard",type=int)
    args=parser.parse_args()
    if args.mode=="freeze":
        freeze()
    else:
        assert 0<=args.shard<2*SHARDS_PER_MODEL
        run(args.shard)
