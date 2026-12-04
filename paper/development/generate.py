import argparse, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scoring"))
from generate import (
    MODELS,
    QuestionRun,
    prompt,
    read,
    render,
    role_text,
    running_list,
    words,
    write,
    Client,
)

p = argparse.ArgumentParser()
p.add_argument("question", type=Path)
p.add_argument("out", type=Path)
p.add_argument("--turns", type=int, default=32)
args = p.parse_args()
if args.out.exists():
    p.error("Use a new output directory")
row = read(args.question)
run = QuestionRun(row, Client(), "development", dict(out=args.out))
rng = random.Random(row["id"])
pool = [
    run.interview(r, MODELS[i % 2]) for i, r in enumerate(rng.sample(range(32), 32))
]
initial = [pool[i] for i in run.select(pool, rng)["complementary"]]
names = (
    "ordinary",
    "facilitated",
    "recent",
    "gap-directed",
    "consultation",
    "critique",
    "running-list",
    "private",
    "fixed-aspects",
    "fixed-peer",
    *MODELS,
)
instructions = read(
    Path(__file__).resolve().parents[2] / "prompts/paper/development/turns.json"
)
aspects = instructions["aspects"]
histories = {name: [] for name in names}
calls = {name: [] for name in names}
roles = [role_text(int(a["id"].rsplit("-", 1)[1]), 2) for a in initial]
start = render(initial)
for t in range(args.turns):
    for name in names:
        history = histories[name]
        recent = history[-4:]
        speaker = t % len(initial)
        instruction = instructions["request"]
        context = start
        previous = [a for k, a in enumerate(history) if k % len(initial) == speaker]

        def call(suffix, model, role, task, supplied, cap):
            answer = run.call(
                f"{name}-{t+1:03d}-{suffix}",
                model,
                prompt(
                    "exchange",
                    question=row["question"],
                    role=role,
                    instruction=task,
                    context=supplied,
                ),
                cap,
            )
            calls[name].append(answer["id"])
            return answer

        if name in ("ordinary", "facilitated"):
            context += instructions["previous"] + render(previous[-1:])
            if name == "facilitated":
                instruction += (
                    "\n"
                    + call(
                        "facilitator",
                        MODELS[0],
                        "Facilitator",
                        instructions["facilitate"],
                        context,
                        120,
                    )["text"]
                )
        elif name == "recent":
            context = render([initial[speaker]] + previous[-1:] + recent)
        elif name == "private":
            context = render([initial[speaker]] + previous)
        else:
            memory = running_list(history)
            context += instructions["memory"] + memory
            if name in ("gap-directed", "fixed-aspects"):
                aspect = aspects[t % len(aspects)]
                if name == "gap-directed":
                    aspect = call(
                        "moderator",
                        MODELS[0],
                        "Moderator",
                        instructions["moderate"] + ", ".join(aspects),
                        context,
                        120,
                    )["text"]
                instruction += instructions["aspect"] + aspect
            if name in ("consultation", "fixed-peer", "critique"):
                if name == "fixed-peer":
                    peer = (speaker + 1) % len(initial)
                else:
                    cue = words(history[-1]["text"] if history else row["question"])
                    peer = max(
                        (i for i in range(len(initial)) if i != speaker),
                        key=lambda i: (
                            len(words(initial[i]["text"]) & cue),
                            -((i - speaker - 1) % len(initial)),
                        ),
                    )
                if name == "critique":
                    feedback = call(
                        "critique",
                        initial[peer]["requested_model"],
                        roles[peer],
                        instructions["critique"],
                        context
                        + instructions["lead"]
                        + render(previous[-1:] or [initial[speaker]]),
                        160,
                    )
                    instruction += instructions["revision"] + feedback["text"]
                else:
                    speaker = peer
        solo = name in MODELS
        answer = call(
            "reply",
            name if solo else initial[speaker]["requested_model"],
            instructions["solo"] if solo else roles[speaker],
            instruction,
            context,
            512,
        )
        history.append(answer)
    write(
        run.directory / "turns.json",
        dict(
            start=[a["id"] for a in initial],
            methods={
                n: dict(answers=[a["id"] for a in histories[n]], calls=calls[n])
                for n in names
            },
        ),
    )
