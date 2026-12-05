"""Make a scoring variant requiring the witness to entail material target details."""
from study_prompts import prompt as _prompt
from pathlib import Path
import sys

ADDITION = (
    _prompt('gap-directed-20261129', 'build_contrastive_scorer.6.4')
)


def main(source, destination):
    text = source.read_text()
    needle = _prompt('gap-directed-20261129', 'build_contrastive_scorer.18.13')
    assert text.count(needle) == 1
    text = text.replace(needle, needle.replace("instructions,", f"instructions + {ADDITION!r},"))
    with destination.open("x") as file:
        file.write(text)


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
