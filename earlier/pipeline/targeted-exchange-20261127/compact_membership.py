"""Compare the compact rosters on the same start and reference decisions."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SELECTED = ROOT.with_name("targeted-exchange-compact-20261127-v1")


def load(name, root):
    sys.path.insert(0, str(root))
    try:
        for key in ("score", "run"):
            sys.modules.pop(key, None)
        spec = importlib.util.spec_from_file_location(name, root / "measure.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def methods():
    selected = load("selected", SELECTED)
    random = load("random_roster", ROOT)
    base, extra = selected.score.load(selected.PLAN), random.score.load(random.PLAN)
    assert base["cells"] == extra["cells"]
    assert base["source_plan_sha256"] == extra["source_plan_sha256"]
    assert selected.score.sha(selected.PRIVATE) == random.score.sha(random.PRIVATE)
    plan = {**base, "main_contrasts": [
        *base["main_contrasts"], *extra["main_contrasts"],
        ["selected_private", "random_private"], ["selected_exchange", "random_exchange"]]}
    return selected, random, plan


def merge(selected, random):
    banks, supplement = selected.banks(), random.banks()
    assert banks.keys() == supplement.keys()
    for key, row in banks.items():
        other = supplement[key]
        assert row["start"] == other["start"] and row["arms"][selected.ANCHOR] == other["arms"][random.ANCHOR]
        for arm in random.ARMS:
            assert arm not in row["arms"]
            row["arms"][arm] = other["arms"][arm]
    return banks


def summarize(selected, random, banks):
    selected.PLAN = ROOT / "combined-plan.remote.json"
    selected.ARMS += random.ARMS
    return selected.summarize(banks)


if __name__ == "__main__":
    main, additional, frozen = methods()
    main.score.save(ROOT / "combined-plan.remote.json", frozen)
    print(json.dumps(summarize(main, additional, merge(main, additional))))
