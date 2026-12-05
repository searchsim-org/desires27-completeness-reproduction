"""Complete the compact factorial with the already frozen random rosters."""
from hashlib import sha256
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SOURCE_COMPACT = ROOT.with_name("targeted-exchange-compact-20261127-v1")
spec = importlib.util.spec_from_file_location("compact", SOURCE_COMPACT / "run.py")
compact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compact)

SOURCE, MODEL, archive, total = compact.SOURCE, compact.MODEL, compact.archive, compact.total
PLAN = ROOT / "plan.remote.json"
ARMS = ("random_private", "random_exchange")
read, write = compact.parent.prior.read, compact.parent.prior.write
digest = lambda path: sha256(Path(path).read_bytes()).hexdigest()
instruction = compact.instruction
compact.ROOT, compact.ARMS, compact.PLAN = ROOT, ARMS, PLAN


def freeze():
    plan = read(SOURCE_COMPACT / "plan.remote.json")
    assert not plan["reserved_questions_opened"] and len(plan["cells"]) == 10
    plan.update(arms=ARMS, main_contrasts=[("random_exchange", "ten_independent"),
                ("random_private", "ten_independent"), ("random_exchange", "random_private")],
                compact_random_code_sha256=digest(__file__),
                selected_plan_sha256=digest(SOURCE_COMPACT / "plan.remote.json"))
    write(PLAN, plan)
    (ROOT / "generations").mkdir(exist_ok=True)
    print("Frozen random rosters, two compact conditions, 100 calls.")


def generate():
    plan = read(PLAN)
    assert plan["compact_random_code_sha256"] == digest(__file__)
    assert plan["selected_plan_sha256"] == digest(SOURCE_COMPACT / "plan.remote.json")
    compact.instruction = lambda cell, roster, slot, exchange: instruction(cell, "random", slot, exchange)
    compact.generate()


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
