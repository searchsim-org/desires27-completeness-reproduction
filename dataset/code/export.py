import argparse, gzip, hashlib, json, os, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict


def read(p):
    return json.loads(p.read_text())


def encode(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(
        gzip.compress((encode(obj) + "\n").encode(), compresslevel=3, mtime=0)
    )
    temp.replace(path)


def independent(root):
    records = defaultdict(list)
    for study in ["independent", "review"]:
        folder = root / study
        for p in sorted((folder / "exchange").glob("*.json")):
            meta = read(folder / "private" / p.name)
            q = meta["q"]
            records[study, q].append(
                dict(
                    packet=p.stem,
                    index=meta,
                    targets=read(p)["targets"],
                    judgments={j: read(folder / j / p.name) for j in ["sol", "opus"]},
                )
            )
    return records


def build(task):
    track, q = task
    target = out / "records" / track / (q + ".json.gz")
    if target.exists():
        return
    control = track == "controlled"
    src = "balanced" if q in balanced else "gateway-supplement"
    origin = src if control else track
    archive = root / "archive"
    key = Path(origin) / (q + ".json")
    data = read(archive / "inputs" / key)
    meta = read(archive / "metadata" / key)
    refs = data["references"]
    folder = study / "private" / origin / q
    if control:
        place = root / "controlled/private/study" / q
        receipt = read(place / "receipt.json")
        methods = receipt["methods"]
        names = sorted(
            {
                k
                for m in methods["followups"].values()
                for k in m["initial_setup_calls"] + m["answers"]
            }
        )
        scored = {
            k
            for m in methods["followups"].values()
            for k in m["initial"] + m["answers"]
        }
        score_dir = root / "controlled/scores/study" / q
        audit = root / "controlled/private/additional/study" / q / "audit.json"
    else:
        methods = meta["methods"]
        names = sorted(meta["calls"])
        scored = set(data["answers"])
        score_dir = archive / "scores" / track / q
        audit = archive / "additional" / track / q / "audit.json"
    calls = {}
    answers = {}
    for k in names:
        path = folder / (k + ".json")
        if control and not k.startswith("interview-"):
            path = place / (k + ".json")
        raw = read(path)
        assert raw["id"] == k
        text = raw["text"]
        aid = k if control else sha(text)[:20]
        u = raw["usage"]
        c = {
            f: raw[f]
            for f in [
                "requested_model",
                "served_model",
                "stop",
                "cap",
                "prompt_sha256",
                "speaker",
                "visible",
                "label",
            ]
            if f in raw
        }
        c.update(
            answer=aid,
            input_tokens=u["prompt_tokens"],
            output_tokens=u["completion_tokens"],
            words=len(text.split()),
        )
        calls[k] = c
        assert answers.setdefault(aid, text) == text
        if not control:
            assert (
                meta["calls"][k]["id"] == aid
                and meta["calls"][k]["tokens"] == c["input_tokens"] + c["output_tokens"]
            )
    assert scored <= answers.keys()
    if not control:
        assert all(answers[k] == s for k, s in data["answers"].items())
    qhash = sha(encode([prompt, data["question"], sorted(refs.items())]))
    judgments = {}
    provenance = []
    for judge in ["gemma", "qwen"]:
        labels = read(score_dir / (judge + ".json"))
        assert labels.keys() == scored
        evidence = {}
        archived = None
        for a in sorted(scored):
            v = read(
                root
                / "scoring/cache"
                / judge
                / qhash[:2]
                / qhash
                / "normalized"
                / (sha(answers[a]) + ".json")
            )
            assert v.keys() == refs.keys() == labels[a].keys()
            for r, grade in labels[a].items():
                if v[r][0] == grade:
                    continue
                if grade:
                    if archived is None:
                        from recover import recover

                        archived = recover(
                            root / "scoring/cache" / judge / qhash[:2] / qhash,
                            refs,
                            answers,
                            labels,
                        )
                    options = sorted(archived[a, r])
                    assert options
                    v[r] = [grade, *options[0]]
                else:
                    options = []
                    v[r] = [grade]
                provenance.append(
                    dict(judge=judge, answer=a, reference=r, matching_spans=options)
                )
            evidence[a] = {r: x for r, x in v.items() if x[0] != 0}
            n = len(re.findall(r".+?(?:[.!?](?=\s)|\n+|\Z)", answers[a], re.S))
            assert all(1 <= x[1] <= x[2] <= n for x in evidence[a].values() if x[0])
        judgments[judge] = evidence
    extra = None if track == "overton" else read(audit)
    if extra:
        lookup = extra.get("ids", {})
        for groups in extra["decisions"].values():
            for g in groups:
                for k, (a, b) in g["witnesses"].items():
                    aid = lookup.get(k, k)
                    assert aid in scored and 1 <= a <= b <= len(
                        re.split(r"(?<=[.!?])\s+|\n+", answers[aid].strip())
                    )
    reviews = (
        checks.get(("independent" if control else "review", q), [])
        if control or track in ["balanced", "gateway-supplement"]
        else []
    )
    record = dict(
        track=track,
        id=q,
        community=meta["community"],
        question=data["question"],
        references=refs,
        models=meta["models"],
        prior_use=meta["exposed"],
        quartile=receipt["quartile"] if control else meta["quartile"],
        weight=receipt["weight"] if control else None,
        methods=methods,
        calls=calls,
        answers=answers,
        judgments=judgments,
        reconciled=provenance,
        additional=extra,
        reviews=reviews,
    )
    save(target, record)


def process(task):
    try:
        build(task)
        return 1
    except Exception as exc:
        import traceback

        print(
            "failed",
            task,
            type(exc).__name__,
            traceback.extract_tb(exc.__traceback__)[-1].lineno,
            flush=True,
        )
        return 0


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("study", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--shard", type=int, default=0)
    p.add_argument("--parts", type=int, default=1)
    p.add_argument("--workers", type=int, default=5)
    args = p.parse_args()
    root, study, out = args.root, args.study, args.out
    prompt = (root / "scoring/match.txt").read_text()
    checks = independent(root)
    tasks = sorted(
        (f.parent.name, f.stem) for f in (root / "archive/inputs").glob("*/*.json")
    )
    balanced = {q for t, q in tasks if t == "balanced"}
    tasks += [
        ("controlled", r["id"]) for r in read(root / "controlled/private/study.json")
    ]
    assert len(tasks) == 2711
    tasks = tasks[args.shard :: args.parts]
    with ThreadPoolExecutor(args.workers) as pool:
        n = sum(pool.map(process, tasks))
    print(n, len(tasks))
    if n != len(tasks):
        raise SystemExit(1)
