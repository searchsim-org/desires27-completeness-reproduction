import gzip, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset/records"
RESULTS = ROOT / "dataset/estimates"
TRACKS = [
    "gateway-supplement",
    "deepseek-remainder",
    "balanced",
    "deepseek-balanced",
    "overton",
]


def records(track):
    files = sorted((DATA / track).glob("*.jsonl.gz"))
    if not files:
        raise FileNotFoundError(DATA / track)
    for path in files:
        with gzip.open(path, "rt", encoding="utf8") as stream:
            for line in stream:
                yield json.loads(line)


def scores(record, judge):
    return {
        a: {r: hits.get(r, [0])[0] for r in record["references"]}
        for a, hits in record["judgments"][judge].items()
    }


def metadata(record):
    calls = {
        k: dict(
            id=c["answer"],
            words=c["words"],
            tokens=c["input_tokens"] + c["output_tokens"],
            model=c["requested_model"],
        )
        for k, c in record["calls"].items()
    }
    return dict(record, calls=calls, exposed=record["prior_use"])
