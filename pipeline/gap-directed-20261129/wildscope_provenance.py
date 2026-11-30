"""Trace published cluster summaries to original Reddit comments on development only."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    sample_path = ROOT / "sample.remote.json"
    sample = json.loads(sample_path.read_text())
    assert not sample["released_to_generation"]
    source = Path(sample["source"])
    results, counts = [], defaultdict(Counter)
    for domain, split in sorted(sample["split"].items()):
        assert len(split["development"]) == 4
        for item in split["development"]:
            with (source / item["opinion_file"]).open(newline="") as f:
                comments = defaultdict(list)
                for row in csv.DictReader(f):
                    opinion = (row.get("opinion") or "").strip()
                    if opinion and row["comment_id"] and row["comment_body"]:
                        comments[opinion].append(row)
            clusters = json.loads((source / item["clusters_file"]).read_text())
            assert len(clusters) == item["cluster_count"]
            for group in clusters:
                originals = []
                seen = set()
                for opinion in group["members"]:
                    rows = comments[opinion.strip()]
                    counts[domain]["member_entries"] += 1
                    counts[domain]["unmapped_member_entries"] += not rows
                    for row in rows:
                        if row["comment_id"] not in seen:
                            seen.add(row["comment_id"])
                            originals.append({k: row[k] for k in ("comment_id", "comment_body", "opinion")})
                counts[domain]["clusters"] += 1
                counts[domain]["clusters_with_originals"] += bool(originals)
                results.append({"reference_summary": group["summary"], "originals": originals,
                                "key": [domain, item["id"], group["id"]]})
    dest = ROOT / "development-reference-provenance.remote.json"
    payload = {"sample_sha256": sha256(sample_path.read_bytes()).hexdigest(), "references": results}
    if dest.exists():
        assert json.loads(dest.read_text()) == payload
    else:
        with dest.open("x") as f:
            json.dump(payload, f, ensure_ascii=False)
    print(json.dumps({"development_questions": 12, "by_domain": counts, "sealed_replication_opened": False}))


if __name__ == "__main__":
    main()
