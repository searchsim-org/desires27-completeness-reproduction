"""Prepare and retain the expanded GPT brainstorming bank on the cluster."""
from study_prompts import prompt as _prompt
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
MATRIX = ROOT.parent / "topic-coverage-20261123-v1"
ARMS = {"single": 1, "independent": 10, "sequential": 10}
MODEL = "deepseek-flash"


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, ensure_ascii=False)


def freeze():
    source = load(MATRIX / "plan.remote.json")
    cells = sorted((c for c in source["cells"] if c["family"] == "qwen"),
                   key=lambda c: c["fold"])
    assert [c["fold"] for c in cells] == list(range(5))
    allowed = []
    for c in cells:
        profiles = c["profiles"]
        assert len(profiles) == 10
        briefs = [f"{p['initial_display_name']}, {p['role']}. {p['standpoint_brief']}" for p in profiles]
        allowed.append({"fold": c["fold"], "issue": c["issue"], "question": c["question"], "briefs": briefs})
    (ROOT / "generations").mkdir(exist_ok=True)
    save(ROOT / "generation-plan.remote.json", dict(cells=allowed, model=MODEL, arms=ARMS,
         requested_words=110, reference_text_in_prompts=False, repetitions=1,
         reserved_questions_opened=False,
         evaluation="600-word visible-output primary checkpoint, 300-word sensitivity where eligible"))
    print(json.dumps({"families": ["DeepSeek"], "model": MODEL, "calls": 105}))


def next_prompt(fold, arm, slot):
    path = ROOT / "generations" / f"{fold}-{arm}-{slot}.json"
    if path.exists():
        print(json.dumps({"already_done": True}))
        return
    cell = load(ROOT / "generation-plan.remote.json")["cells"][fold]
    question = cell["question"]
    brief = cell["briefs"][slot]
    statement = (_prompt('brainstorming-family-20261124-deepseek', 'generation.49.17').format(format(question, '')))
    if arm == "single":
        prompt = statement + _prompt('brainstorming-family-20261124-deepseek', 'generation.53.29')
        prompt += "\n".join(f"{i+1}. {b}" for i, b in enumerate(cell["briefs"]))
    else:
        prompt = statement + _prompt('brainstorming-family-20261124-deepseek', 'generation.56.29').format(format(brief, ''))
        if arm == "sequential":
            history = [load(ROOT/"generations"/f"{fold}-{arm}-{i}.json")["text"]
                       for i in range(slot)]
            prompt += "\nDevelop ideas that extend your earlier exploration.\nEarlier contributions:\n"
            prompt += "\n".join(history)
    print(json.dumps({"prompt": prompt, "model": MODEL}))


def ingest(fold, arm, slot):
    p = ROOT / "generations" / f"{fold}-{arm}-{slot}.json"
    record = json.load(sys.stdin)
    assert record["model"] == MODEL and isinstance(record["text"], str) and record["text"].strip()
    assert isinstance(record["provider_usage"], dict)
    save(p, record)
    print(json.dumps({"fold": fold, "arm": arm, "slot": slot}))


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    else:
        mode, raw_fold, arm, raw_slot = sys.argv[1:]
        assert arm in ARMS and raw_fold.isdecimal() and raw_slot.isdecimal()
        fold, slot = int(raw_fold), int(raw_slot)
        assert 0 <= fold < 5 and 0 <= slot < ARMS[arm]
        {"next": next_prompt, "ingest": ingest}[mode](fold, arm, slot)
