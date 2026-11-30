"""Join archived and current grades on the frozen reference manifest."""
from pathlib import Path

import analysis
import run
import score

original = analysis.archived_grades


def archived_grades():
    frame = score.load(score.FRAME)["references"]
    aliases = {}
    for fold in range(5):
        rows = [row for row in frame if row["fold"] == fold]
        aliases[fold] = {row["reference_id"]: row["id"] for row in rows}
        assert len(aliases[fold]) == len(rows)
        assert len(set(aliases[fold].values())) == len(rows)

    source = original()
    remapped = {}
    for key, chunks in source.items():
        fold, _ = key
        alias = aliases[fold]
        assert all(chunk.keys() == alias.keys() for chunk in chunks)
        remapped[key] = [{alias[r]: grade for r, grade in chunk.items()} for chunk in chunks]
    return remapped


if __name__ == "__main__":
    plan = score.load(run.RUN / "plan.remote.json")
    assert score.sha(Path(analysis.__file__)) == plan["analysis_sha256"]
    analysis.archived_grades = archived_grades
    analysis.aggregate()
