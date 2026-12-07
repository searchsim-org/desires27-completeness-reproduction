"""Select four interviews per family. Pass the 32 interviews in generation order and the question ID as seed."""
import random
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

MODELS = ("gemma4-31b-it", "qwen38-27b")


def select(pool, seed):
    lines = []
    owner = []
    for i, a in enumerate(pool):
        for line in a["text"].splitlines():
            line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
            if line:
                lines.append(line)
                owner.append(i)
    x = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(lines)
    sim = (x @ x.T).toarray()
    by = np.stack(
        [sim[:, np.array(owner) == i].max(1, initial=0) for i in range(len(pool))]
    )
    w = np.maximum(
        0, 1 - np.where(np.arange(len(pool))[:, None] != np.array(owner), by, 0).max(0)
    )

    def score(group):
        return float(by[group].max(0) @ w)

    family = [a["requested_model"] for a in pool]
    order = random.Random(seed).sample(range(len(pool)), len(pool))
    keep = []
    for model in MODELS * 4:
        keep.append(
            max(
                (i for i in order if family[i] == model and i not in keep),
                key=lambda i: score(keep + [i]),
            )
        )
    while True:
        options = [keep] + [
            keep[:j] + [i] + keep[j + 1 :]
            for j, k in enumerate(keep)
            for i in order
            if family[i] == family[k] and i not in keep
        ]
        best = max(options, key=score)
        if score(best) <= score(keep) + 1e-10:
            break
        keep = best
    rng = random.Random("speaker-" + seed)
    for start in (0, 1):
        keep[start::2] = rng.sample(keep[start::2], 4)
    return keep
