import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import re

from client import Client, P


def read(p):
    return json.loads(p.read_text())


def write(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False))
    tmp.replace(p)


task = read(P / "instructions.json")
MODELS = ("gemma4-31b-it", "qwen38-27b")
ROLES = read(P / "roles.json")
LIMIT = 512


def prompt(name, **fields):
    return (P / f"{name}.txt").read_text().format(**fields)


def tokens(seq):
    return sum(
        row["usage"]["prompt_tokens"] + row["usage"]["completion_tokens"] for row in seq
    )


def words(text):
    return set(re.findall(r"\b[a-z]{5,}\b", text.lower()))


def role_text(index, grounding):
    name, role, standpoint = ROLES[index]
    return (role, f"{name}, {role}", f"{name}, {role}. {standpoint}")[grounding]


def running_list(answers):
    listed = set()
    for answer in answers:
        for passage in re.split(r"\n+|(?<=[.!?])\s+", answer["text"]):
            passage = re.sub(r"^[-*0-9. )]+", "", passage.strip())
            if len(passage.split()) >= 5:
                listed.add(passage)
    return "\n".join(f"- {p}" for p in sorted(listed)) or "(None)"


def render(answers):
    return "\n".join(f"- {a['text']}" for a in answers) or "(None)"


class QuestionRun:
    def __init__(self, row, api, track, plan):
        self.row = row
        self.question = row["question"]
        self.api = api
        self.plan = plan
        self.directory = Path(plan["out"])
        self.directory.mkdir(parents=True, exist_ok=True)

    def call(self, key, model, text, cap=LIMIT):
        fingerprint = sha256(text.encode()).hexdigest()
        path = self.directory / f"{key}.json"
        if path.exists():
            row = read(path)
            if (row["prompt_sha256"], row["requested_model"], row["cap"]) != (
                fingerprint,
                model,
                cap,
            ):
                raise ValueError(f"Cached call mismatches frozen request: {key}")
            return row
        row = dict(
            self.api.complete(model, text, cap),
            id=key,
            prompt_sha256=fingerprint,
            cap=cap,
        )
        write(path, row)
        return row

    def interview(self, role, model, grounding=2):
        return self.call(
            f"interview-{grounding}-{model}-{role}",
            model,
            prompt(
                "interview", question=self.question, role=role_text(role, grounding)
            ),
        )

    def independent(self, rng):
        groups = {}
        for replicate in range(3):
            indexes = rng.sample(range(32), 16)
            for model in MODELS:
                # A model's answer for a given role is kept fixed within one assignment.
                independent = [
                    self.call(
                        f"independent-{model}-{replicate}-{i}",
                        model,
                        prompt(
                            "interview", question=self.question, role=role_text(i, 2)
                        ),
                    )
                    for i in indexes
                ]
                stem = f"explore-{model}-{replicate}"
                labels = "\n".join(role_text(i, 2) for i in indexes)
                one = self.call(
                    stem + "-one",
                    model,
                    prompt(
                        "individual",
                        question=self.question,
                        roles=labels,
                        previous="(None)",
                        length=task["one_reply"],
                    ),
                    cap=4608,
                )
                many = []
                for i in range(16):
                    response = self.call(
                        f"{stem}-{i}",
                        model,
                        prompt(
                            "individual",
                            question=self.question,
                            roles=labels,
                            previous=render(many[-4:]),
                            length=task["across_turns"],
                        ),
                    )
                    many.append(response)
                groups[stem] = {
                    "independent": [a["id"] for a in independent],
                    "one_reply": [one["id"]],
                    "across_turns": [a["id"] for a in many],
                }
        return groups

    def select(self, pool, rng):
        vocab = [words(a["text"]) for a in pool]
        random_order = rng.sample(range(len(pool)), len(pool))
        picked = {kind: [] for kind in ("random", "individual", "complementary")}
        for kind, members in picked.items():
            covered = set()
            for model in MODELS * 4:
                candidates = [
                    i
                    for i in random_order
                    if pool[i]["requested_model"] == model and i not in members
                ]
                if kind == "random":
                    chosen = candidates[0]
                elif kind == "individual":
                    chosen = max(candidates, key=lambda i: len(vocab[i]))
                else:
                    chosen = max(candidates, key=lambda i: len(vocab[i] - covered))
                members.append(chosen)
                covered.update(vocab[chosen])
        return picked

    def follow(self, label, pool, indexes, member_roles, solo=None):
        initial = [pool[i] for i in indexes]
        calls = []
        answers = []
        aspects = task["aspects"]
        for turn in range(self.plan["turns"]):
            if "deepseek-flash" in MODELS and tokens(calls) > 11000:
                break
            current = turn % len(initial)
            role = role_text(member_roles[indexes[current]], 2)
            model = solo or initial[current]["requested_model"]
            recent = answers[-4:]
            context = initial + recent
            mode = label.split("--")[-1]
            instruction = task["default"]
            if mode == "private":
                context = [initial[current]] + answers[current :: len(initial)]
            elif mode == "ordinary":
                context = initial
            elif mode == "recent":
                context = [initial[current]] + recent
            elif mode in ("fixed-aspects", "gap-directed", "facilitated"):
                if mode == "fixed-aspects":
                    aspect = aspects[turn % len(aspects)]
                else:
                    history = words(render(context))
                    aspect = min(aspects, key=lambda value: len(words(value) & history))
                instruction = task["aspect"].format(aspect=aspect)
                if mode == "facilitated":
                    moderator = self.call(
                        f"{label}-{turn}-facilitator",
                        MODELS[0],
                        prompt(
                            "exchange",
                            question=self.question,
                            role="Facilitator",
                            instruction=task["facilitator"],
                            context=render(context),
                        ),
                        cap=96,
                    )
                    calls.append(moderator)
                    instruction = moderator["text"]
            elif mode in ("selective", "critique"):
                history = words(render(recent))
                current = max(
                    range(len(initial)),
                    key=lambda i: len(
                        words(initial[i]["text"]) - history - words(render(initial[:i]))
                    ),
                )
                role = role_text(member_roles[indexes[current]], 2)
                model = initial[current]["requested_model"]
                if mode == "critique":
                    critic = (current + 1) % len(initial)
                    critique = self.call(
                        f"{label}-{turn}-critique",
                        initial[critic]["requested_model"],
                        prompt(
                            "exchange",
                            question=self.question,
                            role=role_text(member_roles[indexes[critic]], 2),
                            instruction=task["critique"],
                            context=render([initial[current]] + recent),
                        ),
                        cap=160,
                    )
                    calls.append(critique)
                    instruction = task["revision"] + critique["text"]
            visible = running_list(answers) if label.startswith("shared--") else ""
            if visible:
                instruction += task["memory"] + visible
            if solo:
                role = task["solo"]
            reply = self.call(
                f"{label}-{turn}-reply",
                model,
                prompt(
                    "exchange",
                    question=self.question,
                    role=role,
                    instruction=instruction,
                    context=render(context),
                ),
            )
            calls.append(reply)
            answers.append(reply)
        return {
            "initial": [a["id"] for a in initial],
            "answers": [a["id"] for a in answers],
            "initial_tokens": tokens(initial),
            "initial_setup_calls": [a["id"] for a in pool],
            "initial_setup_tokens": tokens(pool),
            "followup_calls": [a["id"] for a in calls],
            "followup_tokens": tokens(calls),
        }

    def run(self, track):
        receipt = self.directory / "receipt.json"
        if receipt.is_file():
            return read(receipt)
        rng = random.Random(self.row["id"])
        roles = rng.sample(range(32), 32)
        pool = [
            self.interview(i, MODELS[position % 2]) for position, i in enumerate(roles)
        ]
        selected = self.select(pool, rng)
        methods = {
            "random": (
                "private",
                "ordinary",
                "facilitated",
                "recent",
                "fixed-aspects",
                "gap-directed",
            ),
            "individual": ("private", "ordinary"),
            "complementary": ("private", "ordinary"),
        }
        blocks = {}
        if track in ("development", "balanced"):
            blocks["independent"] = self.independent(rng)
            profile_roles = roles[:8]
            blocks["profiles"] = {}
            for model in MODELS:
                for grounding in range(3):
                    name = f"{model}-{grounding}"
                    blocks["profiles"][name] = [
                        self.interview(i, model, grounding)["id"] for i in profile_roles
                    ]
            blocks["profiles"]["mixed"] = [a["id"] for a in pool[:8]]
        if track in ("development", "balanced", "gateway-supplement", "overton"):
            followups = {}
            if track in ("development", "balanced"):
                for kind, modes in methods.items():
                    for mode in modes:
                        key = f"{kind}--{mode}"
                        followups[key] = self.follow(key, pool, selected[kind], roles)
            for mode in (
                ("rotation", "selective", *MODELS)
                if "deepseek-flash" in MODELS
                else ("rotation", "selective", "critique", *MODELS)
            ):
                key = f"shared--{mode}"
                followups[key] = self.follow(
                    key,
                    pool,
                    selected["complementary"],
                    roles,
                    solo=mode if mode in MODELS else None,
                )
            blocks["followups"] = followups
        result = {
            "id": self.row["id"],
            "community": self.row["community"],
            "track": track,
            "methods": blocks,
            "models": list(MODELS),
        }
        write(receipt, result)
        return result


TEMPLATE = (P / "controlled.txt").read_text()


def sha(s):
    return sha256(s.encode()).hexdigest()


def visible(method, history):
    solo = method in MODELS
    speaker = "single" if solo else len(history) % 8
    own = [a for a in history if a["speaker"] == speaker]
    peers = (
        [a for a in history if a["speaker"] != speaker][-4:]
        if method == "access"
        else []
    )
    return speaker, own, peers


def labeled(answers):
    return "\n".join(a["label"] + " " + a["text"] for a in answers) or "(none)"


def reply(api, folder, row, initial, method, history):
    t = len(history) + 1
    speaker, own, peers = visible(method, history)
    solo = method in MODELS
    model = method if solo else initial[speaker]["requested_model"]
    role = (
        task["controlled_solo"]
        if solo
        else role_text(int(initial[speaker]["id"].rsplit("-", 1)[1]), 2)
    )
    starts = [dict(a, label=f"I{j+1}") for j, a in enumerate(initial)]
    prompt = TEMPLATE.format(
        question=row["question"],
        role=role,
        initial=labeled(starts),
        own=labeled(own),
        peers=labeled(peers),
    )
    name = "common-first" if t == 1 and not solo else f"{method}-{t:04}"
    path = folder / (name + ".json")
    meta = dict(
        id=name,
        label=f"R{t}",
        speaker=speaker,
        visible=[a["id"] for a in starts + own + peers],
        prompt_sha256=sha(prompt),
        cap=512,
    )
    if not path.exists():
        data = api.complete(model, prompt, 512)
        write(path, dict(**data, **meta))
    v = read(path)
    assert v["requested_model"] == model == v["served_model"] and all(
        v[k] == x for k, x in meta.items()
    )
    assert tokens([v]) > 0
    return v


def prefix(history, start, limit):
    total = start
    out = []
    for a in history:
        total += tokens([a])
        if total > limit:
            break
        out.append(a["id"])
    return out


def controlled(run, reverse):
    rng = random.Random(run.row["id"])
    roles = rng.sample(range(32), 32)
    pool = [run.interview(r, MODELS[i % 2]) for i, r in enumerate(roles)]
    initial = [pool[i] for i in run.select(pool, rng)["random"]]
    if reverse:
        initial = initial[1:] + initial[:1]
    methods = {}
    for name in ("access", "no-access", *MODELS):
        h = []
        while len(h) < 16 or tokens(pool) + tokens(h) <= 84000:
            h.append(reply(run.api, run.directory, run.row, initial, name, h))
        methods[name] = dict(
            initial=[a["id"] for a in initial],
            initial_setup_calls=[a["id"] for a in pool],
            initial_setup_tokens=tokens(pool),
            answers=[a["id"] for a in h],
            prefixes=dict(
                fixed16=[a["id"] for a in h[:16]],
                low=prefix(h, tokens(pool), 54000),
                high=prefix(h, tokens(pool), 84000),
            ),
        )
    write(run.directory / "receipt.json", dict(methods=dict(followups=methods)))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("question", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--design", choices=["balanced", "shared", "controlled"], required=True
    )
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--deepseek", action="store_true")
    a = p.parse_args()
    if a.deepseek:
        if a.design != "shared":
            p.error("DeepSeek applies to the shared comparison")
        MODELS = ("gemma4-31b-it", "deepseek-flash")
    if a.out.exists():
        p.error("Use a new output directory for each run")
    row = read(a.question)
    run = QuestionRun(row, Client(), a.design, dict(turns=8, out=a.out))
    if a.design == "controlled":
        controlled(run, a.reverse)
    else:
        run.run("gateway-supplement" if a.design == "shared" else "balanced")
