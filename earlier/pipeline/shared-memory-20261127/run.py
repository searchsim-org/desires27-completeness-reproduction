"""Add the role-local, condition without shared updates to the matched-start experiment."""
from study_prompts import prompt as _prompt
import argparse
from hashlib import sha256
import json
from pathlib import Path

RUN=Path(__file__).resolve().parent
ROOT=RUN.parent
FAMILIES={"qwen":("matched-start-20261127-v1", "models--Qwen--Qwen2.5-7B-Instruct",
                  "a09a35458c702b33eeacc393d103063234e8bc28"),
          "mistral":("matched-start-mistral-20261127-v1", "models--mistralai--Mistral-7B-Instruct-v0.3",
                  "c170c708c41dac9275d15a8fff4eca08d52bab71")}


def load(p):
    return json.loads(p.read_text())


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def digest(x):
    return sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()


def store(p,d):
    with p.open("x") as f:
        json.dump(d,f,indent=2)


def freeze():
    families={}
    for family,(folder,_,revision) in FAMILIES.items():
        source=ROOT/folder
        plan=load(source/"plan.remote.json")
        assert not plan["reserved_questions_opened"] and len(plan["cells"])==10
        assert plan["revision"]==revision and plan["continuation_budget"]==24000
        receipts={}
        for idx,c in enumerate(plan["cells"]):
            path=source/f"pair-{idx:02d}.remote.json"
            d=load(path)
            assert d["plan_sha256"]==sha(source/"plan.remote.json")
            assert (d["fold"],d["rep"])==(c["fold"],c["rep"])
            assert d["arms"]["society"]["turns"][0]==d["arms"]["solo"]["turns"][0]
            receipts[path.name]=sha(path)
        families[family]={"plan":sha(source/"plan.remote.json"),"pairs":receipts}
    store(RUN/"plan.remote.json",{"families":families,"code":sha(Path(__file__)),
         "analysis":sha(RUN/"analysis.py"),"protocol":sha(RUN/"protocol.md"),
         "reserved_questions_opened":False})
    print(json.dumps({"families":list(families),"pairs":20}))


def generate(family):
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer

    plan=load(RUN/"plan.remote.json")
    assert plan["code"]==sha(Path(__file__))
    folder,repo,revision=FAMILIES[family]
    source=ROOT/folder
    p=source/"plan.remote.json"
    assert sha(p)==plan["families"][family]["plan"]
    old=load(p)
    ceiling,cap,max_turns=(old[n] for n in ("continuation_budget","turn_cap","max_turns"))
    aspects=old["aspects"]
    snapshot=Path("__COMPLETENESS_MODEL_CACHE__")/repo/"snapshots"/revision
    assert torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    tokenizer=AutoTokenizer.from_pretrained(str(snapshot),local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(str(snapshot),local_files_only=True,
        dtype=torch.bfloat16,device_map="cuda",attn_implementation="sdpa").eval()

    def excerpt(text,n):
        return tokenizer.decode(tokenizer.encode(text,add_special_tokens=False)[:n],
                                skip_special_tokens=True).strip()

    for idx,c in enumerate(old["cells"]):
        dest=RUN/f"pair-{family}-{idx:02d}.remote.json"
        if dest.exists():
            assert load(dest)["plan"]==sha(RUN/"plan.remote.json")
            continue
        path=source/f"pair-{idx:02d}.remote.json"
        assert sha(path)==plan["families"][family]["pairs"][path.name]
        pair=load(path)
        reference=pair["arms"]["society"]["turns"]
        first=reference[0]
        turns=[first]
        used=first["input_tokens"]+first["output_tokens"]
        private=[""]*10
        private[0]=excerpt(first["text"],144)
        starting="\n".join(f"[{i+1}] {excerpt(r['text'],48)}" for i,r in enumerate(c["starts"]))
        for t in range(1,max_turns):
            role,aspect=t%10,t%len(aspects)
            p=c["roles"][role]
            prompt=(_prompt('shared-memory-20261127', 'run.95.20').format(format(c['question'], ''), format(p['initial_display_name'], ''), format(p['role'], ''), format(p['standpoint_brief'], ''), format(starting, ''), format(private[role] or '(empty)', ''), format(aspects[aspect], '')))
            if t < len(reference):
                # Prefix and task text are identical. The record and private answer can differ.
                before="\nShared record from recent turns:\n"
                end="\nExplore "
                assert prompt.split(before,1)[0]==reference[t]["prompt"].split(before,1)[0]
                assert prompt.rsplit(end,1)[-1]==reference[t]["prompt"].rsplit(end,1)[-1]
            rendered=tokenizer.apply_chat_template([{"role":"user","content":prompt}],
                                                    tokenize=False,add_generation_prompt=True)
            inputs=tokenizer(rendered,add_special_tokens=False,return_tensors="pt").to("cuda")
            n=inputs.input_ids.shape[1]
            if used+n+cap>ceiling:
                break
            seed=int(digest([old["seed"],c["fold"],c["rep"],t])[:8],16)%(2**31)
            if t < len(reference):
                assert seed==reference[t]["seed"]
            torch.manual_seed(seed)
            with torch.inference_mode():
                ids=model.generate(**inputs,max_new_tokens=cap,do_sample=True,temperature=.7,top_p=.9,
                    pad_token_id=tokenizer.eos_token_id)[0,n:].tolist()
            answer=tokenizer.decode(ids,skip_special_tokens=True).strip()
            assert answer
            turns.append({"turn":t,"prompt":prompt,"text":answer,"input_tokens":n,"output_tokens":len(ids),
                          "seed":seed,"role_slot":role,"aspect":aspect})
            used+=n+len(ids)
            private[role]=excerpt(answer,144)
        assert len(turns)>=17 and used<=ceiling
        store(dest,{"family":family,"fold":c["fold"],"rep":c["rep"],"turns":turns,
                    "unused":ceiling-used,"plan":sha(RUN/"plan.remote.json")})
        print(f"completed {family} pair {idx}",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--freeze",action="store_true")
    p.add_argument("--family",choices=FAMILIES)
    a=p.parse_args()
    freeze() if a.freeze else generate(a.family)
