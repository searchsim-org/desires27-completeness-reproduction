import json
import os
from functools import cache
from pathlib import Path

LOCAL = Path(__file__).resolve().parent
DEFAULT = LOCAL / "prompts" if (LOCAL / "prompts").is_dir() else LOCAL.parent / "prompts"
PROMPTS = Path(os.environ.get("COMPLETENESS_PROMPTS", DEFAULT))


@cache
def catalog(study):
    return json.loads((PROMPTS / f"{study}.json").read_text(encoding="utf-8"))


def prompt(study, key):
    value = catalog(study)[key]
    return catalog("shared")[value["shared"]] if isinstance(value, dict) else value
