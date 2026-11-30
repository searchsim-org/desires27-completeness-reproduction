"""Continue compact solo brainstorming up to each independent run's observed spend."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

RUN=Path(__file__).resolve().parent
SOURCE=RUN.parent/"compact-brainstorming-20261127-v1"
SEED=2026112753
MIN_OUTPUT=96
MAX_EXTRA_CALLS=6


def load(p):
    return json.loads(p.read_text())


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def store(p,d):
    with p.open("x") as f:
        json.dump(d,f,indent=2)


def freeze():
    source=SOURCE/"plan.remote.json"
    plan=load(source)
    assert not plan["reserved_questions_opened"] and len(plan["cells"])==20
    receipts={}
    for c in plan["cells"]:
        name=f"pair-{c['family']}-{c['fold']}-{c['rep']}.remote.json"
        p=SOURCE/name
        assert load(p)["plan_sha256"]==sha(source)
        receipts[name]=sha(p)
    store(RUN/"plan.remote.json",{"gen":sha(Path(__file__)),"source":sha(source),
        "analysis":sha(RUN/"analysis.py"),"score":sha(RUN/"score.py"),
        "protocol":sha(RUN/"protocol.md"),"receipts":receipts,"reserved_questions_opened":False})
    print(json.dumps({"pairs":len(receipts),"reserved_questions_opened":False}))


def generate(family):
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer

    frozen=load(RUN/"plan.remote.json")
    p=SOURCE/"plan.remote.json"
    assert frozen["gen"]==sha(Path(__file__)) and frozen["source"]==sha(p)
    plan=load(p)
    folder,revision=plan["pins"][family]
    model_path=Path("__COMPLETENESS_MODEL_CACHE__")/folder/"snapshots"/revision
    tok=AutoTokenizer.from_pretrained(str(model_path),local_files_only=True)
    model=None
    for c in (row for row in plan["cells"] if row["family"]==family):
        name=f"pair-{family}-{c['fold']}-{c['rep']}.remote.json"
        old=SOURCE/name
        assert sha(old)==frozen["receipts"][name]
        dest=RUN/name
        if dest.exists():
            assert load(dest)["plan"]==sha(RUN/"plan.remote.json")
            continue
        original=load(old)["solo"]
        budget=sum(r["input_tokens"]+r["output_tokens"] for r in c["independent"])
        used=sum(r["input_tokens"]+r["output_tokens"] for r in original)
        extra=[]
        for turn in range(MAX_EXTRA_CALLS):
            inventory=[]
            for r in original+extra:
                lines=[l.strip().split(" | ",1)[0] for l in r["text"].splitlines()
                       if re.match(r"^\s*(?:[-*]|\d+[.)])\s+",l)]
                inventory.extend(lines[:8])
            if not inventory:
                inventory=[r["text"] for r in original+extra]
            # Keep the record short and preserve the order of earlier positions.
            memory=tok.decode(tok.encode("\n".join(dict.fromkeys(inventory)),add_special_tokens=False)[:144],
                              skip_special_tokens=True)
            prompt=(_prompt('compact-budget-extension-20261127', 'run.79.20').format(format(c['question'], ''), format(memory, '')))
            rendered=tok.apply_chat_template([{"role":"user","content":prompt}],tokenize=False,
                                              add_generation_prompt=True)
            enc=tok(rendered,add_special_tokens=False,return_tensors="pt")
            n=enc.input_ids.shape[1]
            cap=budget-used-n
            if cap<MIN_OUTPUT:
                break
            if model is None:
                assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
                model=AutoModelForCausalLM.from_pretrained(str(model_path),local_files_only=True,
                    dtype=torch.bfloat16,device_map="cuda",attn_implementation="sdpa").eval()
            enc=enc.to("cuda")
            key=f"{SEED}/{family}/{c['fold']}/{c['rep']}/{turn}"
            seed=int(sha256(key.encode()).hexdigest()[:8],16)%(2**31)
            torch.manual_seed(seed)
            with torch.inference_mode():
                ids=model.generate(**enc,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,
                    pad_token_id=tok.eos_token_id)[0,n:].tolist()
            text=tok.decode(ids,skip_special_tokens=True).strip()
            assert text
            used+=n+len(ids)
            extra.append({"text":text,"input_tokens":n,"output_tokens":len(ids),"prompt":prompt,"seed":seed})
        # A cached solo run that already used more than the independent budget is kept
        # only for the common-ceiling comparison; no extra calls can make it comparable.
        comparable=sum(r["input_tokens"]+r["output_tokens"] for r in original)<=budget
        assert not comparable or used<=budget
        store(dest,{"family":family,"fold":c["fold"],"rep":c["rep"],"plan":sha(RUN/"plan.remote.json"),
                    "extra":extra,"comparable":comparable,"budget":budget,"used":used})
        print("completed",family,c["fold"],c["rep"],len(extra),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",action="store_true")
    p.add_argument("--family",choices=("qwen","mistral"))
    a=p.parse_args()
    freeze() if a.freeze else generate(a.family)
