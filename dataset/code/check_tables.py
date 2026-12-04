"""Check table joins one shard at a time and inventory the text edition."""
import collections, gzip, hashlib, json, sys
from pathlib import Path


def check(root):
    counts = collections.Counter()
    questions = {}
    files = {}
    types = collections.defaultdict(set)
    for part in sorted((root / "questions").glob("*.gz")):

        def read(table):
            path = root / table / part.name
            if not path.exists():
                return
            files[str(path.relative_to(root))] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            with gzip.open(path, "rt") as stream:
                for line in stream:
                    row = json.loads(line)
                    counts[table] += 1
                    if table != "matches" or counts[table] % 1000 == 1:
                        for k, v in row.items():
                            types[table + "." + k].add(type(v).__name__)
                    yield row["question_id"], row

        sizes = {}
        for q, r in read("questions"):
            assert q not in sizes
            sizes[q] = r["reference_size"]
            assert questions.setdefault(q, r["reference_size"]) == sizes[q]
        refs = {(q, r["reference_id"]) for q, r in read("positions")}
        assert len(refs) == sum(sizes.values())
        calls = {}
        answers = set()
        for q, r in read("calls"):
            calls[q, r["call_id"]] = r["visible_calls"]
            answers.add((q, r["answer_id"]))
        for (q, k), seen in calls.items():
            assert all((q, v) in calls for v in seen)
        for q, r in read("sequences"):
            assert (q, r["call_id"]) in calls
        seen = collections.defaultdict(set)
        for q, r in read("matches"):
            a = q, r["answer_id"]
            k = r["reference_id"]
            assert a in answers and (q, k) in refs and k not in seen[a]
            seen[a].add(k)
        assert all(len(v) == sizes[q] for (q, _), v in seen.items())
        for table in ["evidence", "reviews"]:
            for q, r in read(table):
                assert r["reference_id"] in seen[q, r["answer_id"]]
        candidates = set()
        for q, r in read("candidates"):
            assert (q, r["answer_id"]) in answers
            candidates.add((q, r["candidate_id"]))
        groups = set()
        for q, r in read("groups"):
            assert all((q, k) in candidates for k in r["candidates"])
            groups.add((q, r["judge"], r["representative"]))
        for q, r in read("additional_evidence"):
            assert (q, r["answer_id"]) in answers and (
                q,
                r["judge"],
                r["representative"],
            ) in groups
    assert len(files) == len(list(root.glob("*/*.jsonl.gz")))
    manifest = dict(
        questions=len(questions),
        positions=sum(questions.values()),
        rows=counts,
        types={k: sorted(v) for k, v in types.items()},
        sha256=files,
    )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(len(questions), sum(questions.values()), counts)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
