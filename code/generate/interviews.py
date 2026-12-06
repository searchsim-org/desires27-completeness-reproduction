"""Run the interview and source comparisons for one question."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from random import Random
from client import Client

here = Path(__file__).resolve().parents[2] / "prompts/selection"
MODELS = {"gemma": "gemma4-31b-it", "qwen": "qwen38-27b"}
roles = json.loads((here / "roles.json").read_text())
prompt = (here / "inventory.txt").read_text()
brief = (here / "perspectives.txt").read_text()
evidence = (here / "focused.txt").read_text()


def read(path):
    return json.loads(path.read_text())


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(dump(value))
    temporary.replace(path)


def h(*parts):
    return hashlib.sha256(dump(parts).encode()).hexdigest()


def material(question):
    refs = {str(i): v["position"] for i, v in enumerate(question["reference"])}
    excerpts = {
        f"{i}_{k}": text.strip()
        for i, v in enumerate(question["reference"])
        for k, text in enumerate(v["excerpts"])
        if text.strip()
    }
    return refs, excerpts


def ask(api, d, m, text):
    cost = 0
    for i in range(3):
        path = d / "inventory-calls" / (h(m, text, i) + ".json")
        if not path.exists():
            res = api.request(
                "/chat/completions",
                dict(
                    model=MODELS[m],
                    temperature=0.65,
                    max_tokens=760,
                    chat_template_kwargs={"enable_thinking": False},
                    messages=[dict(role="user", content=text)],
                ),
            )
            save(path, res)
        res = read(path)
        assert res["model"] == MODELS[m]
        cost += res["usage"]["total_tokens"]
        v = res["choices"][0]["message"]["content"] or ""
        if v.strip():
            return v.strip(), cost, res["choices"][0]["finish_reason"]
    raise ValueError("empty")


def general(api, r, d):
    out = d / "inventory.json"
    if out.exists():
        return
    excerpts = list(material(r)[1].values())
    rng = Random(h("inventory", r["id"]))
    rng.shuffle(excerpts)
    order = list(range(8))
    rng.shuffle(order)
    answers = {}
    cost = {}
    stop = {}
    for mode in ["closed", "open"]:
        first = []
        cost[mode] = []
        for i in range(16):
            k = i % 8
            key = mode + "_" + str(i)
            notes = first if i >= 8 else []
            supplied = excerpts[i::16] if mode == "open" else []
            text = prompt + dump(
                dict(
                    question=r["question"],
                    perspective=roles[order[k]],
                    excerpts=supplied,
                    first_round=notes,
                )
            )
            v, t, stop[key] = ask(api, d, ["gemma", "qwen"][k % 2], text)
            if i < 8:
                first.append(v)
            answers[key] = v
            cost[mode].append(t)
    save(out, dict(answers=answers, cost=cost, stop=stop))


def specific(api, r, d):
    out = d / "tailored.json"
    if out.exists():
        return
    family = ["gemma", "qwen"][int(h("author", r["id"]), 16) % 2]
    planning = 0
    for i in range(5):
        v, c, _ = ask(
            api, d, family, brief + "\nQuestion\n" + r["question"] + "\n" + " " * i
        )
        planning += c
        try:
            briefs = json.loads(v[v.index("[") : v.rindex("]") + 1])
            assert len(briefs) == len(set(briefs)) == 8 and all(
                isinstance(x, str) and x.strip() for x in briefs
            )
            break
        except (ValueError, TypeError, AssertionError):
            pass
    else:
        raise ValueError("briefs")
    Random(h("assign", r["id"])).shuffle(briefs)
    answers = []
    cost = []
    stop = []
    for i, b in enumerate(briefs):
        text = prompt + dump(
            dict(question=r["question"], perspective=b, excerpts=[], first_round=[])
        )
        v, c, t = ask(api, d, ["gemma", "qwen"][i % 2], text)
        answers.append(v)
        cost.append(c)
        stop.append(t)
    save(
        out,
        dict(
            answers=answers,
            cost=cost,
            stop=stop,
            planning=planning,
            author=family,
            briefs=briefs,
        ),
    )


def choose(api, r, d):
    a = read(d / "inventory.json")
    b = read(d / "tailored.json")
    texts = [a["answers"]["closed_" + str(i)] for i in range(8)] + b["answers"]
    ids = list(range(16))
    Random(h("order", r["id"])).shuffle(ids)
    family = ["gemma", "qwen"][int(h("selector", r["id"]), 16) % 2]
    for rule in ["choose", "rank"]:
        out = d / (rule + "-members.json")
        if out.exists():
            continue
        alternatives = []
        cost = 0
        instructions = (here / (rule + ".txt")).read_text()
        for attempt in range(18):
            text = (
                instructions
                + dump(
                    dict(
                        question=r["question"],
                        answers=[
                            dict(id=i + 1, text=texts[k]) for i, k in enumerate(ids)
                        ],
                    )
                )
                + " " * attempt
            )
            if attempt >= 6:
                text += (here / "format.txt").read_text()
            v, c, _ = ask(api, d, family, text)
            cost += c
            for block in re.findall(r"\[[0-9,\s]+\]", v):
                try:
                    candidate = json.loads(block)
                except ValueError:
                    continue
                if sorted(candidate) == list(range(1, 17)):
                    alternatives.append(candidate)
            try:
                order = json.loads(v[v.index("[") : v.rindex("]") + 1])
                assert sorted(order) == list(range(1, 17))
                order = [ids[i - 1] for i in order]
                break
            except (TypeError, ValueError, AssertionError):
                pass
        else:
            if not alternatives:
                raise ValueError("ranking")
            order = [ids[i - 1] for i in alternatives[-1]]
        chosen = sum([[i for i in order if i % 2 == f][:4] for f in [0, 1]], [])
        save(
            out,
            dict(
                selector=family,
                order=order,
                chosen=chosen,
                cost=cost,
                attempts=attempt + 1,
            ),
        )


def norm(t):
    return " ".join(re.findall(r"\w+", t.lower()))


def grade(api, d, judge, q, ref, answers):
    keys = sorted(answers, key=lambda k: h("hide2", answers[k], k))
    if not keys:
        return {}
    text = (
        "Discussion question\n"
        + q
        + "\n\n"
        + evidence
        + "\nReference position\n"
        + ref
        + "\n\nPassages\n"
        + "\n\n".join(str(i + 1) + ". " + answers[k] for i, k in enumerate(keys))
    )
    for attempt in range(2):
        p = d / "focused" / judge / (h(text, attempt) + ".json")
        if not p.exists():
            save(
                p,
                api.request(
                    "/chat/completions",
                    dict(
                        model=MODELS[judge],
                        temperature=0.12 * attempt,
                        max_tokens=900,
                        chat_template_kwargs={"enable_thinking": False},
                        messages=[dict(role="user", content=text)],
                    ),
                ),
            )
        res = read(p)
        assert res["model"] == MODELS[judge]
        v = res["choices"][0]["message"]["content"] or ""
        try:
            a = json.loads(v[v.index("[") : v.rindex("]") + 1])
            out = {}
            for row in a:
                i = int(row["id"])
                assert 1 <= i <= len(keys)
                k = keys[i - 1]
                label = row["label"].lower().strip()
                assert label in ["full", "partial", "absent", "unclear"]
                quote = norm(row["quote"] or "")
                ok = bool(quote and quote in norm(answers[k]))
                out[k] = dict(label=label, cited=ok)
            if len(out) == len(keys) == len(a):
                return out
        except (
            AssertionError,
            IndexError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
        ):
            pass
    if len(keys) == 1:
        return {keys[0]: dict(label="invalid", cited=False)}
    mid = len(keys) // 2
    return {
        k: v
        for z in [keys[:mid], keys[mid:]]
        for k, v in grade(api, d, judge, q, ref, {i: answers[i] for i in z}).items()
    }


def score_interviews(api, r, d, judge):
    out = d / ("membership-" + judge + ".json")
    if out.exists():
        return
    a = read(d / "inventory.json")
    texts = [a["answers"]["closed_" + str(i)] for i in range(8)] + read(
        d / "tailored.json"
    )["answers"]
    result = {}
    for k, ref in material(r)[0].items():
        rng = Random(h("mix", r["id"], k))
        left = list(range(8))
        right = list(range(8, 16))
        rng.shuffle(left)
        rng.shuffle(right)
        scores = {}
        for i in range(0, 8, 2):
            ids = left[i : i + 2] + right[i : i + 2]
            scores.update(
                grade(api, d, judge, r["question"], ref, {t: texts[t] for t in ids})
            )
        result[k] = [scores[i] for i in range(16)]
    save(out, result)


def split(r, refs):
    ids = sorted(refs, key=lambda k: h("held-source-v1", r["id"], k))
    return set(ids[: (len(ids) + int(h("odd", r["id"]), 16) % 2) // 2])


def withhold(api, r, d):
    out = d / "half.json"
    if out.exists():
        return
    refs, mem = material(r)
    shown = split(r, refs)
    rng = Random(h("inventory", r["id"]))
    ids = list(mem)
    rng.shuffle(ids)
    order = list(range(8))
    rng.shuffle(order)
    ans = {}
    cost = []
    stop = {}
    first = []
    for i in range(16):
        k = i % 8
        key = "half_" + str(i)
        supplied = [mem[t] for t in ids[i::16] if t.split("_")[0] in shown]
        text = prompt + dump(
            dict(
                question=r["question"],
                perspective=roles[order[k]],
                excerpts=supplied,
                first_round=first if i >= 8 else [],
            )
        )
        v, t, stop[key] = ask(api, d, ["gemma", "qwen"][k % 2], text)
        if i < 8:
            first.append(v)
        ans[key] = v
        cost.append(t)
    save(out, dict(shown=sorted(shown), answers=ans, cost=cost, stop=stop))


def score_sources(api, r, d, judge):
    from sklearn.feature_extraction.text import TfidfVectorizer

    out = d / ("half-" + judge + ".json")
    if out.exists():
        return
    refs, _ = material(r)
    texts = read(d / "inventory.json")["answers"] | read(d / "half.json")["answers"]
    keys = list(texts)
    x = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(
        list(refs.values()) + list(texts.values())
    )
    sim = (x[: len(refs)] @ x[len(refs) :].T).toarray()
    result = {}
    for i, (k, ref) in enumerate(refs.items()):
        choices = {
            name: sorted(
                [t for t in keys if t.startswith(name + "_")],
                key=lambda t: sim[i, keys.index(t)],
                reverse=True,
            )[:2]
            for name in ["closed", "half", "open"]
        }
        unique = {h(texts[t]): texts[t] for g in choices.values() for t in g}
        votes = grade(api, d, judge, r["question"], ref, unique)
        result[k] = {
            name: [dict(key=t, **votes[h(texts[t])]) for t in g]
            for name, g in choices.items()
        }
    save(out, result)


def run(api, question, output):
    if len(question["reference"]) < 2:
        raise ValueError(
            "Supply at least two positions for the withholding comparison."
        )
    settings = output / "question.json"
    if settings.exists() and read(settings) != question:
        raise ValueError("Use a separate output folder for each question.")
    save(settings, question)
    general(api, question, output)
    specific(api, question, output)
    choose(api, question, output)
    withhold(api, question, output)
    for judge in MODELS:
        score_interviews(api, question, output, judge)
        score_sources(api, question, output, judge)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(Client(), read(args.question), args.output)
