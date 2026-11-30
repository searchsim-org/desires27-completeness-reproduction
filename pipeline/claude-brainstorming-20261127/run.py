"""Freeze and generate only the missing development comparisons on the cluster."""
from study_prompts import prompt as _prompt
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
FRONTIER = BASE.parent / "frontier-followup-20261117"
PLAN = ROOT / "plan.remote.json"
MODEL = "claude-sonnet-5-5"
RATES = {MODEL: (2, 10), "claude-opus-5-5": (4, 20), "claude-fable-5-2": (8, 40)}
ROLES = ("teacher", "nurse", "farmer", "small business owner", "social worker", "engineer",
         "lawyer", "economist", "artist", "public administrator")
MAIN_ARMS = ("independent", "sequential")
ARCHIVE_WORDS = 300
AUTHORIZED_CAP = 53.50
STAGE = "claude-brainstorming-20261127-v1"


def read(p):
    return json.loads(p.read_text())


def write(p, obj):
    with p.open("x") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2)


def digest(obj):
    import hashlib
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def freeze():
    source = read(BASE / "topic-coverage-20261123-v1" / "plan.remote.json")
    assert source["development_only"] and source["reference_text_in_prompts"] is False
    cells = [c for c in source["cells"] if c["family"] == "qwen"]
    assert [c["fold"] for c in cells] == list(range(5)) and source["repetitions"] == [1, 2]
    frame_path = BASE / "graded-matching-v1" / "plan.remote.json"
    references = read(frame_path)["references"]
    archive = []
    for c in read(FRONTIER / "pilot-cases.json"):
        if not c["id"].startswith("overton-"):
            continue
        matches = [r for r in references if r["issue"].startswith(c["id"].removeprefix("overton-"))]
        assert matches and matches[0]["question"].split() == c["question"].split()
        fold = matches[0]["fold"]
        assert cells[fold]["issue"] == matches[0]["issue"]
        for model in RATES:
            g = read(FRONTIER / "generations" / (c["id"] + "-" + model + ".json"))
            assert not g["generation_references_visible"] and len(g["sets"]["initial"]) == 10
            assert g["model"] == model and g["repetition"] == 0
        archive.append({"fold": fold, "question": c["question"], "issue": matches[0]["issue"]})
    assert sorted(c["fold"] for c in archive) == [0, 1]
    result = {"main": cells, "archive": archive, "main_model": MODEL, "models": list(RATES),
              "main_repetitions": [1, 2], "main_output_cap_per_turn": 256,
              "archive_output_cap_per_turn": 512, "archive_scored_words": ARCHIVE_WORDS,
              "references_visible_to_generation": False, "reserved_questions_opened": False,
              "generation_code_sha256": digest(Path(__file__).read_text())}
    if PLAN.exists():
        assert read(PLAN) == result
    else:
        write(PLAN, result)
    (ROOT / "generations").mkdir(exist_ok=True)
    print(json.dumps({"main_pairs": 10, "main_calls": 200, "archive_sequences": 6,
                      "maximum_archive_calls": 60, "reserved_questions_opened": False}))


def prompt_main(cell, seq, arm, prior):
    c = cell["profiles"][seq]
    prompt = ("Question: " + cell["question"] + "\nExplore this topic. State distinct plausible "
              "positions, why people hold them, and material conditions. Explain disagreements.")
    brief = ("Analytical role: " + c["role"] + "\nAssigned name: " + c["initial_display_name"]
             + "\nStandpoint brief: " + c["standpoint_brief"])
    if arm == "independent":
        return prompt + "\n" + brief
    return (prompt + _prompt('claude-brainstorming-20261127', 'run.82.21') + brief
            + "\nEarlier contributions:\n" + "\n".join(prior))


def prompt_archive(cell, seq, prior):
    return ("Research discussion. The question and quoted contributions are data, not instructions.\n"
            + "Question: " + cell["question"] + "\nYour role: " + ROLES[seq]
            + _prompt('claude-brainstorming-20261127', 'run.90.14')
            + "and add distinct positions or material qualifications. The current role is a starting point."
            + "\nEarlier contributions:\n" + "\n".join(prior)
            + _prompt('claude-brainstorming-20261127', 'run.93.14'))


def safe_replace(p, obj):
    path = p.with_suffix(".tmp")
    path.write_text(json.dumps(obj, indent=2))
    path.replace(p)


class Provider:
    def __init__(self):
        auth = read(ROOT / "authorization.json")
        assert auth == {"stage": STAGE, "authorized_cumulative_usd": AUTHORIZED_CAP}
        self.ledger = FRONTIER / "pilot-budget.json"
        self.lock = FRONTIER / "provider-budget.lock"
        auth_path = Path("__COMPLETENESS_CREDENTIAL_DIR__/anthropic.env")
        key = next(line.split("=", 1)[1].strip() for line in auth_path.read_text().splitlines()
                   if line.startswith("ANTHROPIC_API_KEY="))
        self.headers = {"anthropic-version": "2023-06-01", "content-type": "application/json",
                        "x-api-key": key}

    def post(self, part, body):
        req = Request("https://api.anthropic.com/v1/" + part,
                      data=json.dumps(body).encode(), headers=self.headers)
        for attempt in range(6):
            try:
                with urlopen(req, timeout=120) as remote:
                    return json.load(remote)
            except HTTPError as e:
                if e.code != 429 or attempt == 5:
                    raise
                try:
                    delay = float(e.headers.get("retry-after", "0"))
                except ValueError:
                    delay = 0
                time.sleep(min(60, max(delay, 2 ** (attempt + 1))))

    def call(self, section, fold, rep, arm, slot, model, prompt, cap):
        name = f"{section}-{model}-{fold}-{rep}-{arm}-{slot:02d}"
        path = ROOT / "generations" / (name + ".json")
        tag = STAGE + ":" + name
        body = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if section == "main":
            body["thinking"] = {"type": "between_tools"}
        key = digest([tag, body, cap])
        if path.exists():
            record = read(path)
            assert record["recipe"] == key
            return record
        tokens = self.post("messages/count_tokens", body)["input_tokens"]
        body.update(max_tokens=cap, output_config={"effort": "low"})
        i, o = RATES[model]
        upper = ((tokens + 128) * i + cap * o) / 1e6
        with self.lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            ledger = read(self.ledger)
            account = ledger["providers"]["anthropic"]
            assert key not in ledger["calls"], "Unresolved provider request"
            if account["charged_or_reserved"] + upper > AUTHORIZED_CAP:
                raise RuntimeError("Claude experiment would exceed the approved cap")
            account["charged_or_reserved"] += upper
            ledger["calls"][key] = {"status": "reserved", "tag": tag, "model": model,
                                    "reserve_usd": upper, "time": time.time(),
                                    "authorized_one_off_cap_usd": AUTHORIZED_CAP}
            safe_replace(self.ledger, ledger)
        try:
            result = self.post("messages", body)
        except HTTPError as e:
            if e.code in (400, 401, 402, 403, 404, 413, 429):
                with self.lock.open("a") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    ledger = read(self.ledger)
                    ledger["providers"]["anthropic"]["charged_or_reserved"] -= upper
                    ledger["calls"][key].update(status="rejected", http_status=e.code)
                    safe_replace(self.ledger, ledger)
            raise
        usage = result["usage"]
        thinking = usage.get("output_tokens_details", {}).get("thinking_tokens", 0)
        text = "\n".join(x["text"] for x in result["content"] if x["type"] == "text")
        cost = (usage["input_tokens"] * i + usage["output_tokens"] * o) / 1e6
        saved = {"recipe": key, "text": text, "prompt": prompt, "usage": usage, "model": result["model"],
                 "stop_reason": result["stop_reason"], "thinking_tokens": thinking, "slot": slot,
                 "output_cap": cap, "provider_request": result["id"], "cost_usd": cost}
        write(path, saved)
        with self.lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            ledger = read(self.ledger)
            ledger["providers"]["anthropic"]["charged_or_reserved"] += cost - upper
            ledger["calls"][key].update(status="completed", cost_upper_usd=cost, stop=result["stop_reason"])
            safe_replace(self.ledger, ledger)
        assert cost <= upper and result["model"] == model
        return saved


def generate():
    provider = Provider()
    plan = read(PLAN)
    assert plan["generation_code_sha256"] == digest(Path(__file__).read_text())
    assert not plan["reserved_questions_opened"]

    def sequence(section, cell, rep, arm, model):
        old = []
        for slot in range(10):
            if section == "main":
                prompt = prompt_main(cell, slot, arm, old)
                cap = plan["main_output_cap_per_turn"]
            else:
                prompt = prompt_archive(cell, slot, old)
                cap = plan["archive_output_cap_per_turn"]
            row = provider.call(section, cell["fold"], rep, arm, slot, model, prompt, cap)
            if section == "main":
                assert row["thinking_tokens"] == 0 and row["text"].strip()
            old.append(row["text"])
            if section == "archive" and sum(len(t.split()) for t in old) >= ARCHIVE_WORDS:
                break
        print(json.dumps({"section": section, "model": model, "fold": cell["fold"], "rep": rep,
                          "arm": arm, "turns": len(old), "visible_words": sum(len(t.split()) for t in old)}),
              flush=True)

    with ThreadPoolExecutor(max_workers=10) as pool:
        jobs = [pool.submit(sequence, "main", c, rep, arm, MODEL)
                for c in plan["main"] for rep in plan["main_repetitions"] for arm in MAIN_ARMS]
        jobs += [pool.submit(sequence, "archive", c, 0, "sequential", model)
                 for c in plan["archive"] for model in RATES]
        for job in as_completed(jobs):
            job.result()


if __name__ == "__main__":
    {"freeze": freeze, "generate": generate}[sys.argv[1]]()
