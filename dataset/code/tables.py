"""Export flat, streaming tables. Text stays in this edition."""
import argparse, collections, contextlib, gzip, json, os, re
from pathlib import Path
from package import load, sha, encode
from messages import verified, templates


def rows(d):
    q = sha(d["id"])
    track = d["track"]

    def emit(table, **fields):
        return table, dict(question_id=q, track=track, **fields)

    yield emit(
        "questions",
        source_id=d["id"],
        question=d["question"],
        community=d["community"],
        models=d["models"],
        prior_use=d["prior_use"],
        quartile=d["quartile"],
        weight=d["weight"],
        reference_size=len(d["references"]),
    )
    for r, text in d["references"].items():
        yield emit("positions", reference_id=r, text=text)
    prompts = verified(d)
    for k, c in d["calls"].items():
        v = prompts[k]
        yield emit(
            "calls",
            call_id=k,
            answer_id=c["answer"],
            model=c["requested_model"],
            served_model=c.get("served_model"),
            role=v["role"],
            visible_calls=v["visible"],
            system=templates["system"].strip(),
            prompt=v["prompt"],
            prompt_sha256=c["prompt_sha256"],
            reply=d["answers"][c["answer"]],
            input_tokens=c["input_tokens"],
            output_tokens=c["output_tokens"],
            cap=c["cap"],
            stop=c.get("stop"),
            words=c["words"],
        )
    for design, block in d["methods"].items():
        for name, m in block.items():
            seqs = (
                {"members": m}
                if isinstance(m, list)
                else {k: v for k, v in m.items() if isinstance(v, list)}
            )
            if isinstance(m, dict):
                seqs.update(m.get("prefixes", {}))
            for kind, keys in seqs.items():
                for i, k in enumerate(keys, 1):
                    assert k in d["calls"]
                    yield emit(
                        "sequences",
                        design=design,
                        method=name,
                        sequence=kind,
                        step=i,
                        call_id=k,
                    )
    flags = {
        (x["judge"], x["answer"], x["reference"]): x["matching_spans"]
        for x in d.get("reconciled", [])
    }
    for a, reply in d["answers"].items():
        if a not in d["judgments"]["gemma"]:
            continue
        parts = re.findall(r".+?(?:[.!?](?=\s)|\n+|\Z)", reply, re.S)
        for r in d["references"]:
            grades = {}
            for j in ["gemma", "qwen"]:
                vote = d["judgments"][j][a].get(r, [0])
                grades[j] = {0: "absent", 1: "partial", 2: "full", None: "unclear"}[
                    vote[0]
                ]
                if vote[0]:
                    first, last = vote[1:3]
                    quote = "".join(parts[first - 1 : last])
                    assert quote.strip() and quote in reply
                    yield emit(
                        "evidence",
                        answer_id=a,
                        reference_id=r,
                        judge=j,
                        first=first,
                        last=last,
                        quote=quote,
                        recovered=(j, a, r) in flags,
                        alternatives=encode(flags.get((j, a, r), [])),
                    )
            yield emit("matches", answer_id=a, reference_id=r, **grades)
    extra = d["additional"]
    if extra:
        lookup = extra.get("ids", {})

        def answer(k):
            return lookup.get(k, k)

        candidate_id = {v: int(k) for k, v in extra["candidates"].items()}
        for t, sources in extra["sources"].items():
            for j, k in sources:
                assert answer(k) in d["answers"]
                yield emit(
                    "candidates",
                    candidate_id=candidate_id[t],
                    text=t,
                    extractor=j,
                    answer_id=answer(k),
                )
        for j, groups in extra["decisions"].items():
            assert sorted(int(k) for g in groups for k in g["candidates"]) == sorted(
                candidate_id.values()
            )
            for g in groups:
                ref = candidate_id[g["position"]]
                nearest = g["nearest"]
                if nearest is not None:
                    nearest = str(nearest)
                yield emit(
                    "groups",
                    judge=j,
                    representative=ref,
                    candidates=list(map(int, g["candidates"])),
                    decision=g["decision"],
                    nearest=nearest,
                )
                for k, (first, last) in g["witnesses"].items():
                    reply = d["answers"][answer(k)]
                    parts = re.split(r"(?<=[.!?])\s+|\n+", reply.strip())
                    assert 1 <= first <= last <= len(parts)
                    yield emit(
                        "additional_evidence",
                        judge=j,
                        representative=ref,
                        answer_id=answer(k),
                        first=first,
                        last=last,
                        passage=" ".join(parts[first - 1 : last]),
                    )
    for packet in d["reviews"]:
        meta = packet["index"]
        for j, judgments in packet["judgments"].items():
            for item in judgments:
                t = str(item["target"])
                refs = meta.get("refs")
                r = (
                    refs[int(t) - 1]
                    if refs
                    else next(
                        k
                        for k, v in d["references"].items()
                        if v == packet["targets"][t]
                    )
                )
                assert d["references"][r] == packet["targets"][t]
                hits = {str(x["id"]): x for x in item["full"]}
                uncertain = set(map(str, item["unclear"]))
                for k, a in meta["keys"].items():
                    hit = hits.get(k, {})
                    quote = hit.get("quote", "")
                    assert quote in d["answers"][a]
                    yield emit(
                        "reviews",
                        packet=packet["packet"],
                        judge=j,
                        answer_id=a,
                        reference_id=r,
                        requirements=item["requires"],
                        label="full"
                        if hit
                        else "unclear"
                        if k in uncertain
                        else "other",
                        quote=quote,
                        reason=hit.get("reason", ""),
                    )


def export(records, out, track):
    files = sorted((records / track).glob("*.json.gz"))
    counts = collections.Counter()
    for i in range(0, len(files), 75):
        with contextlib.ExitStack() as stack:
            handles = {}
            for p in files[i : i + 75]:
                for table, row in rows(load(p)):
                    if table not in handles:
                        path = out / table / f"{track}-{i//75:03}.jsonl.gz"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        stream = stack.enter_context(path.open("wb"))
                        handles[table] = stack.enter_context(
                            gzip.GzipFile(
                                filename="",
                                fileobj=stream,
                                mode="wb",
                                compresslevel=4,
                                mtime=0,
                            )
                        )
                    handles[table].write((encode(row) + "\n").encode())
                    counts[table] += 1
    (out / (track + ".json")).write_text(json.dumps(counts, indent=2))
    print(track, dict(counts))


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("records", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("track")
    args = p.parse_args()
    export(args.records, args.out, args.track)
