import os, json, hashlib, re, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = {"gemma": "gemma4-31b-it", "qwen": "qwen38-27b"}
PROMPT = (ROOT.parents[1] / "prompts/paper/judging/match.txt").read_text()


def read(p):
    return json.loads(Path(p).read_text())


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def save(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.{time.time_ns()}.tmp")
    tmp.write_text(dump(v))
    tmp.replace(p)


def segments(s):
    pieces = [
        m.group()
        for m in re.finditer(r".+?(?:[.!?](?=\s)|\n+|\Z)", s, re.S)
        if m.group()
    ]
    assert "".join(pieces) == s and s.strip()
    return dict(enumerate(pieces, 1))


def parse(obj, answers, refs):
    def integer(x):
        if type(x) == int:
            return x
        if isinstance(x, str) and re.fullmatch("[0-9]+", x):
            return int(x)
        raise ValueError("invalid ID")

    checked = list(map(integer, obj["checked"]))
    if sorted(checked) != sorted(answers):
        raise ValueError("incomplete")
    result = {i: {j: [0] for j in refs} for i in answers}
    for i, j, label, a, b in obj["rows"]:
        i, j, a, b = map(integer, (i, j, a, b))
        grade = {"F": 2, "P": 1, "U": None}[label]
        if grade:
            if not (type(a) == type(b) == int and 1 <= a <= b <= len(answers[i])):
                raise ValueError("range")
            quote = "".join(answers[i][k] for k in range(a, b + 1))
            if not quote.strip():
                raise ValueError("blank")
            if result[i][j][0] == grade:
                continue
            if result[i][j] != [0]:
                raise ValueError("conflicting labels")
            result[i][j] = [grade, a, b]
        else:
            if result[i][j][0] not in (0, None):
                raise ValueError("conflicting labels")
            result[i][j] = [None]
    return result


def score(api, judge, question, answers, refs, folder):
    material = dict(question=question, references=refs, answers=answers)
    text = PROMPT + "\n" + dump(material)
    for attempt in range(2):
        p = folder / "calls" / (digest(text + str(attempt)) + ".json")
        if not p.exists():
            res = api.request(
                "/chat/completions",
                dict(
                    model=MODELS[judge],
                    temperature=attempt * 0.15,
                    max_tokens=3600,
                    chat_template_kwargs={"enable_thinking": False},
                    messages=[dict(role="user", content=text)],
                ),
            )
            save(p, dict(response=res, inputs=material, prompt_hash=digest(PROMPT)))
        res = read(p)["response"]
        if res["model"] != MODELS[judge]:
            raise RuntimeError("unexpected model " + res["model"])
        choice = res["choices"][0]
        try:
            if choice["finish_reason"] != "stop":
                continue
            raw = choice["message"]["content"]
            obj = json.loads(raw[raw.index("{") : raw.rindex("}") + 1])
            return parse(obj, answers, refs)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            pass
    if len(answers) > 1:
        keys = list(answers)
        mid = len(keys) // 2
        return {
            i: v
            for group in (keys[:mid], keys[mid:])
            for i, v in score(
                api, judge, question, {k: answers[k] for k in group}, refs, folder
            ).items()
        }
    if len(refs) > 1:
        keys = list(refs)
        mid = len(keys) // 2
        i = next(iter(answers))
        return {
            i: {
                j: v
                for group in (keys[:mid], keys[mid:])
                for j, v in score(
                    api, judge, question, answers, {k: refs[k] for k in group}, folder
                )[i].items()
            }
        }
    return {i: {j: [None, "format"] for j in refs} for i in answers}


def batches(keys, texts):
    batch = []
    size = 0
    for k in keys:
        n = len(texts[k])
        if batch and (len(batch) >= 10 or size + n > 15000):
            yield batch
            batch = []
            size = 0
        batch.append(k)
        size += n
    if batch:
        yield batch


def evaluate(api, judge, packet, output, cache, priority=None):
    question = packet["question"]
    refs = packet["references"]
    answers = packet["answers"]
    if not refs or not answers:
        raise ValueError("empty inputs")
    qhash = digest(dump([PROMPT, question, sorted(refs.items())]))
    folder = cache / judge / qhash[:2] / qhash
    ids = {k: digest(s) for k, s in answers.items()}
    texts = {ids[k]: v for k, v in answers.items()}
    needed = set(ids.values()) if priority is None else {ids[k] for k in priority}

    def path(h):
        return folder / "normalized" / (h + ".json")

    def export():
        saved = {h: read(path(h)) for h in texts if path(h).exists()}
        scores = {
            k: {r: v[0] for r, v in saved[h].items()}
            for k, h in ids.items()
            if h in saved
        }
        save(output, scores)
        return len(scores)

    keys = sorted(h for h in needed if not path(h).exists())
    for group in batches(keys, texts):
        table = dict(enumerate(group, 1))
        passages = {i: segments(texts[h]) for i, h in table.items()}
        votes = {h: {} for h in group}
        rk = sorted(refs, key=digest)
        for offset in range(0, len(rk), 12):
            rids = dict(enumerate(rk[offset : offset + 12], 1))
            result = score(
                api,
                judge,
                question,
                passages,
                {i: refs[k] for i, k in rids.items()},
                folder,
            )
            for i, labels in result.items():
                votes[table[i]].update({rids[j]: v for j, v in labels.items()})
        for h, v in votes.items():
            assert v.keys() == refs.keys()
            save(path(h), v)
    return export()
