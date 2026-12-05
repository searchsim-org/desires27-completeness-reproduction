"""Use the archive's question-local canonical identifier for a one-to-one join."""
import importlib.util

import run
import score

run.SOURCE = run.ROOT / "topic-coverage-20261123-v1"
import analysis


def original(family):
    directory = run.ROOT / run.FAMILIES[family][0]
    spec = importlib.util.spec_from_file_location("matched_analysis", directory / "analysis.py")
    archived = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(archived)
    frame = score.load(score.FRAME)["references"]
    by_fold = {}
    for fold in range(5):
        rows = [r for r in frame if r["fold"] == fold]
        aliases = {r["reference_id"]:r["id"] for r in rows}
        assert len(aliases) == len(set(aliases.values())) == len(rows)
        by_fold[fold] = aliases
    starts = {}
    for key, chunks in archived.archived_grades().items():
        aliases = by_fold[key[0]]
        assert all(c.keys() == aliases.keys() for c in chunks)
        starts[key] = [{aliases[r]: v for r,v in c.items()} for c in chunks]
    links = directory / "scoring" / "links.remote.json"
    manifest = score.load(directory / "scoring" / "manifest.json")
    assert score.sha(links) == manifest["links_sha256"]
    arms = {(d["fold"],d["rep"],d["arm"]):d for d in score.load(links)}
    return directory, archived, starts, arms


analysis.original = original

if __name__ == "__main__":
    analysis.summarize()
