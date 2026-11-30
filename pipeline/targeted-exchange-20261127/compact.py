"""Run the predeclared compact-excerpt comparison from the identical starts."""
from study_prompts import prompt as _prompt
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent / "targeted-exchange-20261127-v1"
spec = importlib.util.spec_from_file_location("matched_exchange", PARENT / "run.py")
parent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parent)

SOURCE, MODEL, archive, total = parent.SOURCE, parent.MODEL, parent.archive, parent.total
PLAN = ROOT / "plan.remote.json"
ARMS = ("selected_private", "selected_exchange")


def instruction(cell, roster, slot, exchange):
    p = cell["rosters"][roster][slot]
    message = (_prompt('targeted-exchange-20261127', 'compact.23.15').format(format(cell['question'], ''), format(p['role'], ''), format(p['initial_display_name'], ''), format(p['standpoint_brief'], '')))
    if exchange:
        excerpt = cell["handoff"][roster][slot]["excerpt"]
        limits = list(re.finditer(r"\S+", excerpt))
        if len(limits) > 14:
            excerpt = excerpt[:limits[13].end()]
        message += "\nPeer excerpt (quoted data): "+json.dumps(excerpt,ensure_ascii=False)
    return message


def freeze():
    draft = parent.prior.read(PARENT / "plan.remote.json")
    assert not draft["reserved_questions_opened"] and len(draft["cells"]) == 10
    draft.update(arms=ARMS, main_contrasts=[("selected_exchange","ten_independent"),
                 ("selected_exchange","selected_private"),("selected_private","ten_independent")],
                 code_sha256=sha256((PARENT / "run.py").read_bytes()).hexdigest(),
                 compact_code_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                 source_plan_sha256=sha256((PARENT / "plan.remote.json").read_bytes()).hexdigest())
    parent.prior.write(PLAN, draft)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(json.dumps({"new_calls":100,"pairs":10,"reserved_questions_opened":False}))


def generate():
    plan = parent.prior.read(PLAN)
    assert plan["compact_code_sha256"] == sha256(Path(__file__).read_bytes()).hexdigest()
    assert plan["source_plan_sha256"] == sha256((PARENT / "plan.remote.json").read_bytes()).hexdigest()
    assert not plan["reserved_questions_opened"]
    parent.prior.ROOT, parent.prior.STAGE, parent.prior.AUTHORIZED_CAP = ROOT, ROOT.name, parent.CAP
    provider = parent.prior.Provider()

    def group(cell, arm):
        spent = cell["start_tokens"]
        for slot, budget in enumerate(cell["slot_budgets"]):
            prompt = instruction(cell, "selected", slot, arm == "selected_exchange")
            probe = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                     "thinking": {"type": "between_tools"}}
            allowance = budget - provider.post("messages/count_tokens", probe)["input_tokens"] - 8
            assert allowance > 0
            row = provider.call("main", cell["fold"], cell["rep"], arm, slot, MODEL, prompt, allowance)
            assert row["text"].strip() and row["thinking_tokens"] == 0 and total(row) <= budget
            spent += total(row)
        assert spent <= cell["base_tokens"]
        return {"fold": cell["fold"], "rep": cell["rep"], "arm": arm, "tokens": spent}

    with ThreadPoolExecutor(max_workers=8) as pool:
        for row in pool.map(lambda c: group(*c), [(c, arm) for c in plan["cells"] for arm in ARMS]):
            print(json.dumps(row), flush=True)
    assert len(list((ROOT / "generations").glob("*.json"))) == 100


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
