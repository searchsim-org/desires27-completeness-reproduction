"""Reconstruct the exact user message and visible calls for every generation."""
import hashlib, json, re
from pathlib import Path

P = Path(__file__).resolve().parents[2] / "prompts/paper/generation"
roles = json.loads((P / "roles.json").read_text())
task = json.loads((P / "instructions.json").read_text())
templates = {p.stem: p.read_text() for p in P.glob("[a-z]*.txt")}


def role(k):
    name, job, brief = roles[int(k.split("-")[-1])]
    level = int(k.split("-")[1]) if k.startswith("interview-") else 2
    return [job, f"{name}, {job}", f"{name}, {job}. {brief}"][level]


def words(s):
    return set(re.findall(r"\b[a-z]{5,}\b", s.lower()))


def memory(texts):
    parts = {
        re.sub(r"^[-*0-9. )]+", "", p.strip())
        for s in texts
        for p in re.split(r"\n+|(?<=[.!?])\s+", s)
        if len(p.split()) >= 5
    }
    return "\n".join("- " + s for s in sorted(parts)) or "(None)"


def messages(d):
    calls = d["calls"]

    def text(k):
        return d["answers"][calls[k]["answer"]]

    def render(keys):
        return "\n".join("- " + text(k) for k in keys) or "(None)"

    def emit(k, template, actor, seen, **fields):
        msg = templates[template].format(question=d["question"], role=actor, **fields)
        return k, dict(prompt=msg, role=actor, visible=list(dict.fromkeys(seen)))

    for k in calls:
        if k.startswith(("interview-", "independent-")):
            yield emit(k, "interview", role(k), [])
    for g in d["methods"].get("independent", {}).values():
        briefs = "\n".join(map(role, g["independent"]))
        for kind in ["one_reply", "across_turns"]:
            for i, k in enumerate(g[kind]):
                prev = g[kind][max(0, i - 4) : i]
                yield emit(
                    k,
                    "individual",
                    briefs,
                    prev,
                    roles=briefs,
                    previous=render(prev),
                    length=task[kind],
                )
    for name, g in d["methods"]["followups"].items():
        start = g["initial"]
        for i, k in enumerate(g["answers"]):
            history = g["answers"][:i]
            if d["track"] == "controlled":
                c = calls[k]
                speaker = c["speaker"]
                actor = (
                    task["controlled_solo"]
                    if speaker == "single"
                    else role(start[speaker])
                )
                own = [v for v in history if calls[v]["speaker"] == speaker]
                peers = (
                    [v for v in history if calls[v]["speaker"] != speaker][-4:]
                    if name == "access"
                    else []
                )
                assert c["visible"] == start + own + peers

                def labeled(keys):
                    return (
                        "\n".join(
                            (
                                "I" + str(start.index(x) + 1)
                                if x in start
                                else "R" + str(history.index(x) + 1)
                            )
                            + " "
                            + text(x)
                            for x in keys
                        )
                        or "(none)"
                    )

                yield emit(
                    k,
                    "controlled",
                    actor,
                    c["visible"],
                    initial=labeled(start),
                    own=labeled(own),
                    peers=labeled(peers),
                )
                continue
            mode = name.split("--")[-1]
            recent = history[-4:]
            speaker = i % len(start)
            context = start + recent
            seen = []
            instruction = task["default"]
            if mode == "private":
                context = [start[speaker]] + history[speaker :: len(start)]
            elif mode == "ordinary":
                context = start
            elif mode == "recent":
                context = [start[speaker]] + recent
            elif mode in ("fixed-aspects", "gap-directed", "facilitated"):
                aspects = task["aspects"]
                aspect = (
                    aspects[i % len(aspects)]
                    if mode == "fixed-aspects"
                    else min(
                        aspects, key=lambda x: len(words(x) & words(render(context)))
                    )
                )
                instruction = task["aspect"].format(aspect=aspect)
                if mode == "facilitated":
                    helper = f"{name}-{i}-facilitator"
                    yield emit(
                        helper,
                        "exchange",
                        "Facilitator",
                        context,
                        instruction=task["facilitator"],
                        context=render(context),
                    )
                    seen.append(helper)
                    instruction = text(helper)
            elif mode in ("selective", "critique"):
                speaker = max(
                    range(len(start)),
                    key=lambda j: len(
                        words(text(start[j]))
                        - words(render(recent))
                        - words(render(start[:j]))
                    ),
                )
                if mode == "critique":
                    helper = f"{name}-{i}-critique"
                    visible = [start[speaker]] + recent
                    yield emit(
                        helper,
                        "exchange",
                        role(start[(speaker + 1) % len(start)]),
                        visible,
                        instruction=task["critique"],
                        context=render(visible),
                    )
                    seen.append(helper)
                    instruction = task["revision"] + text(helper)
            if name.startswith("shared--"):
                instruction += task["memory"] + memory(map(text, history))
                seen += history
            actor = task["solo"] if mode in d["models"] else role(start[speaker])
            yield emit(
                k,
                "exchange",
                actor,
                context + seen,
                instruction=instruction,
                context=render(context),
            )


def verified(d):
    result = {}
    for k, v in messages(d):
        assert (
            hashlib.sha256(v["prompt"].encode()).hexdigest()
            == d["calls"][k]["prompt_sha256"]
        ), k
        assert result.setdefault(k, v) == v
    assert result.keys() == d["calls"].keys()
    return result
