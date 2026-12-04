import hashlib, json, math, re, sys
from collections import Counter, defaultdict

STOP = set(
    "a an the and or of to in on for with as at by is are was were be been being "
    "it its this that these those i me my we us our you your they them their "
    "he she his her have has had do does did should would could can will "
    "about from than then there here which what who how".split()
)


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def tokens(value):
    return [
        t for t in re.findall(r"[a-z]+(?:'[a-z]+)?", value.lower()) if t not in STOP
    ]


def fit_vectors(texts):
    docs = [Counter(tokens(t)) for t in texts]
    df = Counter(t for d in docs for t in d)
    idf = {t: math.log((1 + len(docs)) / (1 + n)) + 1 for t, n in df.items()}
    return idf


def vector(text, idf):
    counts = Counter(tokens(text))
    weights = {t: (1 + math.log(n)) * idf[t] for t, n in counts.items() if t in idf}
    norm = math.sqrt(sum(w * w for w in weights.values()))
    return {t: w / norm for t, w in weights.items()} if norm else {}


def cosine(a, b):
    return sum(w * b.get(t, 0) for t, w in a.items())


def medoid(texts, idf):
    if not texts:
        raise ValueError("A candidate reference needs at least one training text")
    vectors = [vector(t, idf) for t in texts]
    scores = [sum(cosine(v, u) for u in vectors) for v in vectors]
    best = max(range(len(texts)), key=lambda i: (scores[i], sha(texts[i])))
    return texts[best]


def representatives(rows):
    people = {}
    for row in rows:
        k = row["question"], row["user"]
        v = row["cluster_kmeans"], row["freeresponse"]
        if people.setdefault(k, v) != v:
            raise ValueError("Conflicting participant rows")
    groups = defaultdict(list)
    for (q, user), (cluster, text) in people.items():
        groups[q, cluster].append((user, text))
    selected = {}
    for (q, c), members in sorted(groups.items()):
        ordered = sorted(members, key=lambda item: sha(f"20261009|{q}|{c}|{item[0]}"))
        n = max(1, min(len(ordered) - 1, math.ceil(2 * len(ordered) / 3)))
        selected[q, c] = [text for _, text in ordered[:n]]
    idf = fit_vectors([t for group in selected.values() for t in group])
    for (q, c), texts in selected.items():
        yield dict(
            question=q,
            reference_id=sha(f"{q}|cluster|{c}"),
            text=medoid(texts, idf).strip(),
        )


if __name__ == "__main__":
    for row in representatives(map(json.loads, sys.stdin)):
        print(json.dumps(row, ensure_ascii=False))
