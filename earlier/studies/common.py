import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        if read(path) != value:
            raise ValueError(f"Existing output differs: {path}")
        return
    temporary = path.with_suffix(".tmp")
    temporary.write_text(data, encoding="utf-8")
    temporary.replace(path)


def prompt(name, **fields):
    return (ROOT / "prompts" / f"{name}.txt").read_text(encoding="utf-8").format(**fields)


def token_count(reply):
    return reply["input_tokens"] + reply["output_tokens"]


def models_label(track):
    return {"fixed-development": "gemma-qwen", "fixed-deepseek-development": "gemma-deepseek"}.get(track, track)
