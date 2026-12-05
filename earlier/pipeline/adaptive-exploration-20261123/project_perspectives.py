"""Build a remote-only semantic map and export anonymous coordinates and match classes."""
import json
from pathlib import Path

import numpy as np
from sklearn.manifold import TSNE, trustworthiness
import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path("__COMPLETENESS_ARCHIVE__/interview-design-20261118")
SCORING = ROOT / "topic-coverage-20261123-v1/scoring"
FRAME = ROOT / "graded-matching-v1/plan.remote.json"
MODEL = Path("__COMPLETENESS_MODEL_CACHE__/models--BAAI--bge-base-en-v1.5/snapshots/a5beb1e3e68b9ab74eb54cfd186867f64f240e1a")
FAMILIES = ("qwen", "mistral")


def load(path):
    return json.loads(path.read_text())


def stable(labels):
    if all(x == "F" for x in labels):
        return True
    if all(x not in {"F", "U"} for x in labels):
        return False
    return None


def main():
    torch.set_num_threads(4)
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    model = AutoModel.from_pretrained(MODEL, local_files_only=True).eval()
    manifest = load(SCORING / "manifest.json")
    links = load(SCORING / "links.remote.json")
    refs = load(FRAME)["references"]
    assert len(refs) == 279
    grades = {}
    for label, spec in manifest["packets"].items():
        if label == "check":
            continue
        payload = load(SCORING / "responses" / (label + ".validated.remote.json"))["grades"]
        assert set(spec["case_ids"]) == payload.keys()
        grades[spec["chunk_key"]] = dict(zip(spec["reference_ids"], (payload[c] for c in spec["case_ids"])))
    selected = {(r["fold"], r["family"], r["policy"], r["repetition"]): r["chunk_keys"]
                for r in links if r["checkpoint"] == 10 and r["policy"] in {"standpoint", "single_sequence"}}
    assert len(selected) == 40

    def match(q, family, policy, rep, rid):
        labels = [grades[k][rid] for k in selected[q, family, policy, rep]]
        if "F" in labels:
            return "F"
        return "U" if "U" in labels else "A"

    points = []
    diagnostics = []
    for q in range(5):
        units = [r for r in refs if r["fold"] == q]
        assert len(units) > 30
        batch = tok([r["reference"] for r in units], padding=True, truncation=True,
                    return_tensors="pt", max_length=256)
        with torch.inference_mode():
            vectors = torch.nn.functional.normalize(model(**batch).last_hidden_state[:, 0]).numpy()
        coord = TSNE(n_components=2, perplexity=12, learning_rate="auto", init="pca", metric="cosine",
                     random_state=20261123).fit_transform(vectors)
        diagnostics.append({"question": q+1, "positions": len(units),
                            "trustworthiness_k5": float(trustworthiness(vectors, coord, n_neighbors=5, metric="cosine"))})
        coord = (coord - coord.mean(axis=0)) / (np.abs(coord - coord.mean(axis=0)).max() or 1)
        for unit, (x, y) in zip(units, coord):
            classes = {}
            for family in FAMILIES:
                a, b = (stable([match(q, family, policy, rep, unit["reference_id"]) for rep in (1, 2)])
                        for policy in ("standpoint", "single_sequence"))
                classes[family] = ("varies" if None in (a, b) else
                                   {(True, True): "both", (True, False): "society",
                                    (False, True): "single", (False, False): "neither"}[a, b])
            points.append(dict(question=q+1, x=round(float(x), 5), y=round(float(y), 5), **classes))
    print(json.dumps({"points": points, "projection_audit": diagnostics,
                      "model_revision": MODEL.name, "perplexity": 12, "seed": 20261123,
                      "raw_text_exported": False}))


if __name__ == "__main__":
    main()
