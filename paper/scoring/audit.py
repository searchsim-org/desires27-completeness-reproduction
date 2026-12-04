from hashlib import sha256
from pathlib import Path
import json
import os
import re
import time

ROOT = Path(__file__).resolve().parent
MODELS = ("gemma4-31b-it", "qwen38-27b")
EXTRACT = (ROOT.parents[1] / "prompts/paper/additional/extract.txt").read_text()


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(f".{os.getpid()}.{time.time_ns()}.tmp")
    temp.write_text(dump(value))
    temp.replace(path)


def numbered(values):
    return dict(enumerate(values, 1))


def segments(text):
    return numbered(re.split(r"(?<=[.!?])\s+|\n+", text.strip()))


def cached(api, folder):
    def call(model, prompt, cache_key):
        key = sha256(dump([model, prompt, cache_key]).encode()).hexdigest()
        path = folder / (key + ".json")
        if not path.exists():
            response = api.request(
                "/chat/completions",
                dict(
                    model=model,
                    temperature=0.15,
                    max_tokens=8192,
                    chat_template_kwargs={"enable_thinking": False},
                    messages=[dict(role="user", content=prompt)],
                ),
            )
            atomic(path, dict(response=response, prompt=prompt))
        response = json.loads(path.read_text())["response"]
        if response["model"] != model:
            raise RuntimeError("Model mismatch")
        choice = response["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Incomplete reply")
        raw = choice["message"]["content"]
        decoder = json.JSONDecoder()
        objects = []
        cursor = 0
        while (start := raw.find("{", cursor)) >= 0:
            try:
                obj, cursor = decoder.raw_decode(raw, start)
                if isinstance(obj, dict) and ("groups" in obj or "rows" in obj):
                    objects.append(obj)
            except ValueError:
                cursor = start + 1
        if objects:
            return objects[-1]
        return json.loads(raw[raw.index("{") : raw.rindex("}") + 1])

    return call


def ask(call, model, instruction, data, parse):
    for attempt in range(3):
        try:
            return parse(call(model, instruction + "\n" + dump(data), str(attempt)))
        except (ValueError, IndexError, KeyError, TypeError, AttributeError) as e:
            if attempt == 2:
                raise ValueError("Unresolved response format") from e


def number(x):
    if type(x) == int or isinstance(x, str) and x.isdecimal():
        return int(x)
    raise ValueError("Invalid identifier")
