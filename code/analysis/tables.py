"""Report paired estimates from the saved question-level analyses."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "dataset/estimates"
OUT = ROOT / "build"
NAMES = {
    "access": "Discussion",
    "no-access": "Private revision",
    "gemma4-31b-it": "One Gemma agent",
    "qwen38-27b": "One Qwen agent",
}
LIMITS = {
    "high": "84000 tokens",
    "low": "54000 tokens",
    "fixed16": "16 replies",
    "spend": "Matched tokens",
    "words": "Matched words",
}


def rounded(value):
    return f"{round(float(value), 1) or 0:.1f}"


def scores(a, b, interval):
    return dict(
        zip(
            ("first", "second", "difference", "ci95_low", "ci95_high"),
            map(rounded, (a, b, a - b, *interval)),
        )
    )


def controlled():
    for judge in ("gemma", "qwen"):
        path = SOURCE / f"study-{judge}-summary.json"
        pairs = json.loads(path.read_text())["comparisons"]
        for key, pair in pairs.items():
            limit, a, b = key.split("/")
            if a != "access":
                continue
            reverse = pairs[f"{limit}/{b}/{a}"]
            assert pair["included"] == reverse["included"]
            for match in ("full", "any"):
                field = "cumulative_" + match
                yield dict(
                    study="controlled",
                    models="Gemma-Qwen",
                    sample="all",
                    comparison=LIMITS[limit],
                    questions=pair["included"],
                    judge=judge.title(),
                    match="full" if match == "full" else "full-or-partial",
                    first_method=NAMES[a],
                    second_method=NAMES[b],
                    **scores(
                        pair["bounds"][field][0],
                        reverse["bounds"][field][0],
                        pair["intervals"]["difference_" + match],
                    ),
                )


def additions():
    for file, rule in (
        ("overlap", "overlapping groups"),
        ("summary", "identical groups"),
    ):
        data = json.loads((SOURCE / f"study-additional-{file}.json").read_text())
        for limit in ("high", "low"):
            keys = (
                [(limit, "Both", rule)]
                if file == "overlap"
                else [
                    (
                        f"{limit}/{name}/count",
                        judge,
                        rule if name == "strict" else "one judge",
                    )
                    for name, judge in (
                        ("strict", "Both"),
                        ("gemma4-31b-it", "Gemma"),
                        ("qwen38-27b", "Qwen"),
                    )
                ]
            )
            for key, judge, match in keys:
                values = data["observed_only"][key]
                for b in NAMES:
                    if b == "access":
                        continue
                    delta, lo, hi = values["access minus " + b]
                    a_score, b_score = values["access"][0], values[b][0]
                    assert abs(delta - (a_score - b_score)) < 1e-8
                    yield dict(
                        study="controlled",
                        models="Gemma-Qwen",
                        sample="all",
                        comparison=LIMITS[limit],
                        questions=data["observed"],
                        judge=judge,
                        match=match,
                        first_method="Discussion",
                        second_method=NAMES[b],
                        **scores(a_score, b_score, (lo, hi)),
                    )


def method(key):
    labels = {
        **NAMES,
        "deepseek-flash": "One DeepSeek agent",
        "mixed": "Mixed families",
        "ordinary": "Ordinary discussion",
        "private": "Private revision",
        "recent": "Share recent replies",
        "facilitated": "Facilitated discussion",
        "gap-directed": "Gap-directed moderation",
        "fixed-aspects": "Fixed order",
        "rotation": "Fixed rotation",
        "selective": "Selective consultation",
        "critique": "Peer critique",
        "complementary": "Most new words",
        "individual": "Largest vocabulary",
        "random": "Random selection",
    }
    if "--" in key:
        group, exchange = key.split("--")
        suffix = "" if group == "shared" else f" ({labels[group].lower()})"
        return labels[exchange] + suffix
    for model, name in (("gemma4-31b-it", "Gemma"), ("qwen38-27b", "Qwen")):
        if key.startswith(model + "-"):
            profile = ["roles", "roles and names", "roles, names and standpoints"][
                int(key[-1])
            ]
            return f"{name} {profile}"
        if key.startswith(model + " "):
            return key.replace(model, name).replace("_", " ")
    return labels[key]


def archive(additional):
    with (SOURCE / "comparisons.csv").open() as source:
        for row in csv.DictReader(source):
            if (row["metric"] == "additional-count") != additional:
                continue
            suffix = "_count" if additional else "_total_low"
            a, b = (float(row[k + suffix]) for k in "ab")
            assert (
                float(row["difference_low"]) - 1e-7
                <= a - b
                <= float(row["difference_high"]) + 1e-7
            )
            judge = {
                "gemma4-31b-it": "Gemma",
                "qwen38-27b": "Qwen",
                "both-strict-exploratory": "Both",
            }.get(row["judge"], row["judge"].title())
            yield dict(
                study="OvertonBench"
                if row["family"] == "Overton-medoid"
                else row["scope"],
                models="Gemma-Qwen"
                if row["family"] == "Overton-medoid"
                else row["family"],
                sample=row["subset"],
                comparison=row["limit"],
                questions=row["paired"],
                judge=judge,
                match=("identical groups" if judge == "Both" else "one judge")
                if additional
                else row["metric"],
                first_method=method(row["a"]),
                second_method=method(row["b"]),
                **scores(a, b, (row["ci_low"], row["ci_high"])),
            )


def write(name, rows):
    with (OUT / name).open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write("recall.csv", [*controlled(), *archive(False)])
    write("additional.csv", [*additions(), *archive(True)])
