"""Paired development replay with reference-free routing and frozen starts."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.with_name("topic-coverage-20261123-v1")
SNAPSHOT="__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen2.5-7B-Instruct/snapshots/a09a35458c702b33eeacc393d103063234e8bc28"
CEILING=3600
FIXED=(
    "Which overlooked affected group might reasonably take a different position, and under what conditions?",
    "Which overlooked trade-off might lead people to take a different position, and under what conditions?",
    "Which overlooked implementation constraint might lead people to take a different position, and when?",
    "Which overlooked exception might lead people to take a different position, and under what conditions?",
    "Which overlooked long-term consequence might lead people to take a different position, and why?",
)
SEED=2026112903


def load(path):
    return json.loads(path.read_text())


def save(path,value):
    with path.open("x") as f:
        json.dump(value,f,indent=2,ensure_ascii=False)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    source=load(SOURCE/"plan.remote.json")
    assert source["development_only"] and not source["reference_text_in_prompts"]
    cells=[]
    for idx,c in enumerate(source["cells"]):
        if c["family"]!="qwen":
            continue
        db=SOURCE/f"generation-{idx:02d}.sqlite"
        assert sha(db)==load(SOURCE/f"generation-{idx:02d}-receipt.json")["database_sha256"]
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as conn:
            rows=[json.loads(x[0]) for x in conn.execute('select payload from events')]
        for rep in (1,2):
            start=sorted((x for x in rows if x["rep"]==rep and x["policy"]=="standpoint"),
                         key=lambda x:x["sequence"])
            assert [x["sequence"] for x in start]==list(range(10))
            assert all(not x["references_used"] and x["issue"]==c["issue"] for x in start)
            cells.append({"question":c["question"],"issue":c["issue"],"fold":c["fold"],"rep":rep,
                          "roles":c["profiles"][5:],"baseline":start})
    assert len(cells)==10 and len({c["issue"] for c in cells})==5
    save(ROOT/"plan.remote.json",{"cells":cells,"ceiling":CEILING,"seed":SEED,
          "scorer":sha(ROOT/"score.py"),"analysis":sha(ROOT/"measure.py"),"code":sha(Path(__file__)),
          "protocol":sha(ROOT/"protocol.md"),"reserved_questions_opened":False})
    print(json.dumps({"pairs":len(cells),"ceiling":CEILING,"reserved_questions_opened":False}))


def parse(text):
    match=re.search(r"\[.*\]",text,re.S)
    if not match:
        return list(FIXED),True
    try:
        raw=json.loads(match.group())
        if len(raw)!=5 or any(not isinstance(x,str) or not 5<=len(x.split())<=20 or
                              len(x)>138 or not x.rstrip().endswith("?") for x in raw):
            return list(FIXED),True
        if len({x.lower().strip() for x in raw})!=5:
            return list(FIXED),True
        return raw,False
    except (ValueError,TypeError):
        return list(FIXED),True


def total(records):
    return sum(x["input_tokens"]+x["output_tokens"] for x in records)


def run():
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM

    p=ROOT/"plan.remote.json"
    plan=load(p)
    assert plan["code"]==sha(Path(__file__))
    assert torch.cuda.is_available()
    tok=AutoTokenizer.from_pretrained(SNAPSHOT,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(SNAPSHOT,local_files_only=True,
                 dtype=torch.bfloat16,device_map="cuda",attn_implementation="sdpa").eval()

    def encode(prompt):
        s=tok.apply_chat_template([{"role":"user","content":prompt}],tokenize=False,add_generation_prompt=True)
        return tok(s,return_tensors="pt",add_special_tokens=False)

    def generate(cell,slot,prompt,enc,limit,sample=True):
        seed=int(sha256(f"{SEED}/{cell['fold']}/{cell['rep']}/{slot}".encode()).hexdigest()[:8],16)%(2**31)
        torch.manual_seed(seed)
        enc=enc.to("cuda")
        n=enc.input_ids.shape[1]
        opts={"temperature":.7,"top_p":.9} if sample else {}
        with torch.inference_mode():
            ids=model.generate(**enc,max_new_tokens=limit,do_sample=sample,
                 pad_token_id=tok.eos_token_id,**opts)[0,n:].tolist()
        return {"text":tok.decode(ids,skip_special_tokens=True).strip(),"input_tokens":n,
                "output_tokens":len(ids),"prompt":prompt,"max_output":limit,"seed":seed}

    for c in plan["cells"]:
        dest=ROOT/f"pair-{c['fold']}-{c['rep']}.remote.json"
        if dest.exists():
            assert load(dest)["plan"]==sha(p)
            continue
        roles=c["roles"]
        start=c["baseline"][:5]
        trace="\n".join(f"{i+1}. {' '.join(x['text'].split()[:36])}" for i,x in enumerate(start))
        roster="\n".join(f"{i+1}. {x['role']}" for i,x in enumerate(roles))
        prompt=(_prompt('gap-directed-20261129', 'run.118.16').format(format(c['question'], ''), format(trace, ''), format(roster, '')))
        route=generate(c,"router",prompt,encode(prompt),200,False)
        directed,fallback=parse(route["text"])
        prompts={}
        encoded={}
        for arm,probes in (("directed",directed),("fixed",FIXED)):
            prompts[arm]=[(_prompt('gap-directed-20261129', 'run.129.27').format(format(c['question'], ''), format(r['role'], ''), format(r['standpoint_brief'], ''), format(q, '')))
                          for r,q in zip(roles,probes,strict=True)]
            encoded[arm]=[encode(prompt) for prompt in prompts[arm]]
        prefix=total(start)
        route_spent=total([route])
        inputs={arm:sum(e.input_ids.shape[1] for e in es) for arm,es in encoded.items()}
        common=min(256,(CEILING-prefix-max(inputs["fixed"],route_spent+inputs["directed"]))//5)
        assert common>=80,(c["fold"],prefix,route_spent,inputs,common)
        full_fixed=min(400,(CEILING-prefix-inputs["fixed"])//5)
        assert full_fixed>=common
        arms={}
        for arm in ("directed","fixed"):
            limit=common if arm=="directed" else full_fixed
            out=[generate(c,i,s,e,limit) for i,(s,e) in enumerate(zip(prompts[arm],encoded[arm],strict=True))]
            assert all(x["text"] for x in out)
            spent=prefix+total(out)+(route_spent if arm=="directed" else 0)
            assert spent<=CEILING
            arms[arm]={"spent":spent,"outputs":out}
        save(dest,{"fold":c["fold"],"rep":c["rep"],"plan":sha(p),"router":route,
                   "fallback":fallback,"common_output_cap":common,"fixed_output_cap":full_fixed,"arms":arms})
        print(json.dumps({"fold":c["fold"],"rep":c["rep"],"fallback":fallback,"router_tokens":route_spent,
                          "total":{a:r["spent"] for a,r in arms.items()}}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=("freeze","generate"))
    {"freeze":freeze,"generate":run}[p.parse_args().operation]()
