"""Compare a role-conditioned society with a solo model under the same cheap probing rule."""
from study_prompts import prompt as _prompt
from collections import Counter
import json
from pathlib import Path
import re
from hashlib import sha256
import sys

import run as archive

ROOT = Path(__file__).resolve().parent
FIVE_TURNS = 5
FACETS = (
    ("affected people", ("famil", "resident", "worker", "patient", "student", "customer"),
     "Who is directly affected in a different way, and how would that change their position?"),
    ("access", ("access", "disab", "rural", "income", "language", "transport"),
     "What difficulty accessing resources could change someone's position?"),
    ("cost", ("cost", "budget", "pay", "price", "afford", "staff"),
     "Who might bear an overlooked cost, and under what conditions?"),
    ("implementation", ("enforc", "adminis", "implement", "capacity", "train", "monitor"),
     "Which implementation constraint could change whether an approach makes sense?"),
    ("evidence", ("data", "evidence", "uncertain", "measur", "research", "risk"),
     "What uncertainty or evidence could lead people to a different view?"),
    ("exceptions", ("exception", "unless", "only", "case", "when", "depend"),
     "What specific exception or boundary condition could justify a different stance?"),
    ("long-term effects", ("long", "future", "precedent", "sustain", "lasting", "cumul"),
     "Which long-term effect or precedent might matter to someone who disagrees?"),
    ("side effects", ("indirect", "downstream", "external", "spillover", "unintended", "substitut"),
     "What indirect consequence might an overlooked group care about?"),
    ("fairness", ("equit", "fair", "unequal", "burden", "vulner", "right"),
     "What competing idea of fairness or responsibility could change the answer?"),
    ("alternatives", ("alternativ", "instead", "compromis", "phased", "option", "hybrid"),
     "Which workable alternative could attract someone who rejects the apparent choices?"),
    ("roles and authority", ("authorit", "control", "consent", "trust", "choos", "voice"),
     "Who should have a say, and how might a different allocation of authority change the view?"),
)
ROLES = (
    "someone directly affected and constrained by money or time",
    "someone directly affected with substantial prior experience",
    "someone responsible for implementing a decision",
    "someone indirectly affected by what others decide",
    "someone concerned about precedent and long-term consequences",
)


def select(question, positions, used):
    def tally(text):
        return Counter(re.findall(r"[a-z]+", text.lower()))

    query = tally(question)
    memory = [tally(p) for p in positions]

    def rank(i):
        _, terms, _ = FACETS[i]
        novelty = sum(any(w.startswith(terms) for w in record) for record in memory)
        relevance = sum(n for w,n in query.items() if w.startswith(terms))
        return novelty, -relevance, i

    return min(set(range(len(FACETS))) - used, key=rank)


def freeze():
    prior = archive.load(archive.SOURCE / "plan.remote.json")
    assert len(prior["development"]) == 12 and not prior["replication_opened"]
    parent = archive.ROOT.with_name("equal-spend-20261130-v1")
    receipt = archive.load(parent / "plan.remote.json")
    assert not receipt["replication_opened"]
    assert receipt["source_sha256"] == archive.digest(archive.SOURCE/"plan.remote.json")
    manifest = {"source_sha256":receipt["source_sha256"], "traces":receipt["traces"],
                "code_sha256":archive.digest(Path(__file__)), "replication_opened":False}
    with (ROOT/"plan.remote.json").open("x") as file:
        json.dump(manifest,file,indent=2)
    print(json.dumps({"development_threads":len(prior["development"]),"replication_opened":False}))


def generate():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    planpath = ROOT/"plan.remote.json"
    plan = archive.load(planpath)
    old_plan = archive.SOURCE/"plan.remote.json"
    assert plan["code_sha256"] == archive.digest(Path(__file__))
    assert plan["source_sha256"] == archive.digest(old_plan) and not plan["replication_opened"]
    modelpath = archive.MODEL
    tok = AutoTokenizer.from_pretrained(modelpath,local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(modelpath,local_files_only=True,dtype=torch.bfloat16,
                                                device_map="cuda",attn_implementation="sdpa").eval()
    for i,row in enumerate(archive.load(old_plan)["development"]):
        name = f"thread-{i:02d}.remote.json"
        dest = ROOT/name
        if dest.exists():
            assert archive.load(dest)["plan_sha256"] == archive.digest(planpath)
            continue
        oldpath = archive.SOURCE/name
        assert archive.digest(oldpath) == plan["traces"][name]
        old = archive.load(oldpath)
        assert not old["replication_opened"] and old["plan_sha256"] == plan["source_sha256"]
        initials = old["initials"]
        initial_tokens = sum(x["input_tokens"]+x["output_tokens"] for x in initials)
        budget = old["arms"]["informed"]["tokens"]
        blocks = {}
        for arm in ("society","solo"):
            positions = [x["text"] for x in initials]
            used, answers, spent = set(), [], initial_tokens
            for turn in range(FIVE_TURNS):
                slot = select(row["question"],positions,used)
                cue_id, _, cue = FACETS[slot]
                # Cap the memory snippet even for roles that may write longer answers.
                brief = "\n".join("- " + " ".join(p.split()[:14]) for p in positions)
                instruction = (_prompt('equal-spend-20261130', 'cheap_route.111.31').format(format(ROLES[turn], '')) if arm=="society"
                               else _prompt('equal-spend-20261130', 'cheap_route.112.36'))
                prompt = (_prompt('equal-spend-20261130', 'cheap_route.113.26').format(format(row['question'], ''), format(brief, ''), format(instruction, ''), format(cue, '')))
                rendered = tok.apply_chat_template([{"role":"user","content":prompt}],tokenize=False,
                                                   add_generation_prompt=True)
                enc = tok(rendered,add_special_tokens=False,return_tensors="pt")
                n = enc.input_ids.shape[1]
                left = FIVE_TURNS-turn
                cap = min(900,(budget-spent)//left-n)
                if cap<archive.MIN_REPLY:
                    # Keep later turns eligible when this input exceeds its provisional share.
                    break
                seed = 2026113300 + i*100 + turn
                torch.manual_seed(seed)
                enc = enc.to("cuda")
                with torch.inference_mode():
                    ids = model.generate(**enc,max_new_tokens=cap,do_sample=True,temperature=0.7,
                                         top_p=0.9,pad_token_id=tok.eos_token_id)[0,n:].tolist()
                text=tok.decode(ids,skip_special_tokens=True).strip()
                spent += n+len(ids)
                answers.append({"text":text,"input_tokens":n,"output_tokens":len(ids),
                                "cap":cap,"seed":seed,"cue_id":cue_id,"prompt":prompt})
                used.add(slot)
                if text:
                    positions.extend(archive.parts(text))
            assert spent<=budget
            blocks[arm]={"answers":answers,"tokens":spent,"under_spend":budget-spent}
        archive.save(dest,{"index":i,"domain":row["domain"],"budget":budget,"initials":initials,
                           "arms":blocks,"plan_sha256":archive.digest(planpath),"replication_opened":False})
        print(json.dumps({"thread":i,"budget":budget,
            "arms":{a:{"calls":len(x["answers"]),"tokens":x["tokens"]} for a,x in blocks.items()}}),flush=True)


if __name__=="__main__":
    {"freeze":freeze,"generate":generate}[sys.argv[1]]()
