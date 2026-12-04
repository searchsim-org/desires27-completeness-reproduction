"""Build the numerical edition from verified records."""
import argparse, collections, gzip, hashlib, json, re
from pathlib import Path


def encode(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def load(p):
    with gzip.open(p, "rt", encoding="utf8") as f:
        return json.load(f)


def review_labels(d):
    result = []
    for packet in d["reviews"]:
        index = packet["index"]
        keys = index["keys"]
        for judge, rows in packet["judgments"].items():
            for r in rows:
                if "refs" in index:
                    ref = index["refs"][int(r["target"]) - 1]
                else:
                    text = packet["targets"][str(r["target"])]
                    matches = [k for k, v in d["references"].items() if v == text]
                    assert len(matches) == 1
                    ref = matches[0]
                full = [keys[str(x["id"])] for x in r["full"]]
                unclear = [keys[str(i)] for i in r["unclear"]]
                other = [keys[str(i)] for i in r["other"]]
                assert sorted(full + unclear + other) == sorted(keys.values())
                result.append(
                    dict(
                        packet=packet["packet"],
                        judge=judge,
                        reference=ref,
                        full=full,
                        unclear=unclear,
                        other=other,
                    )
                )
    return result


def additions(d):
    a = d["additional"]
    if a is None:
        return None
    ids = a.get("ids", {})
    candidates = {text: int(k) for k, text in a["candidates"].items()}
    groups = {}
    for j, rows in a["decisions"].items():
        groups[j] = [
            dict(
                candidates=g["candidates"],
                position=candidates[g["position"]],
                decision=g["decision"],
                witnesses={ids.get(k, k): v for k, v in g["witnesses"].items()},
            )
            for g in rows
        ]
    sources = {
        str(candidates[t]): [[j, ids.get(k, k)] for j, k in v]
        for t, v in a["sources"].items()
    }
    return dict(decisions=groups, sources=sources, memberships=a.get("memberships"))


def numeric(d, order):
    keep = [
        "track",
        "community",
        "models",
        "prior_use",
        "quartile",
        "weight",
        "methods",
        "judgments",
    ]
    result = {k: d[k] for k in keep}
    result.update(
        id=sha(d["id"]),
        order=order,
        references=sorted(d["references"]),
        calls={
            k: {
                f: v
                for f, v in c.items()
                if f
                in (
                    "answer",
                    "input_tokens",
                    "output_tokens",
                    "words",
                    "stop",
                    "speaker",
                    "visible",
                    "requested_model",
                    "cap",
                )
            }
            for k, c in d["calls"].items()
        },
        additional=additions(d),
        reviews=review_labels(d),
        reconciled=d.get("reconciled", []),
    )

    def check(x):
        if isinstance(x, dict):
            for k, v in x.items():
                check(k)
                check(v)
        elif isinstance(x, list):
            for v in x:
                check(v)
        elif isinstance(x, str) and not re.fullmatch(r"[A-Za-z0-9_.:+-]+", x):
            raise ValueError("Unexpected text field")

    check(result)
    return result


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as stream, gzip.GzipFile(
        filename="", fileobj=stream, mode="wb", compresslevel=6, mtime=0
    ) as f:
        for row in rows:
            f.write((encode(row) + "\n").encode())
    temp.replace(path)


def pack(records, dest, track, order):
    files = sorted(
        (records / track).glob("*.json.gz"),
        key=lambda p: order[p.name.split(".")[0]] if track == "controlled" else p.name,
    )
    counts = collections.Counter()
    for i in range(0, len(files), 75):
        batch = []
        for p in files[i : i + 75]:
            d = load(p)
            r = numeric(d, order[d["id"]] if track == "controlled" else i + len(batch))
            assert set(r["judgments"]["gemma"]) == set(r["judgments"]["qwen"])
            batch.append(r)
            counts.update(
                records=1,
                calls=len(r["calls"]),
                scored_answers=len(r["judgments"]["gemma"]),
                pairs_per_judge=len(r["judgments"]["gemma"]) * len(r["references"]),
                review_rows=len(r["reviews"]),
                reconciled=len(r["reconciled"]),
                audits=int(r["additional"] is not None),
            )
        write(dest / track / f"{i//75:03}.jsonl.gz", batch)
    print(track, dict(counts), flush=True)
    return dict(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("records", type=Path)
    p.add_argument("order", type=Path)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    order = {r["id"]: i for i, r in enumerate(json.loads(args.order.read_text()))}
    counts = {
        t.name: pack(args.records, args.destination, t.name, order)
        for t in sorted(args.records.iterdir())
        if t.is_dir()
    }
    (args.destination / "counts.json").write_text(json.dumps(counts, indent=2) + "\n")
