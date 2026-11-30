from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
TOPIC = "topic-coverage-20261123"
TRACK = "completeness-fast-track-20261127"
CENSUS = "rq-development-closure-20261119/census"


def load(results, directory, name):
    return json.loads((results / directory / f"{name}.json").read_text())


def subtract(a, b):
    return [a[0] - b[1], a[1] - b[0]]


def average(intervals):
    return [mean(lo) for lo in zip(*intervals, strict=True)]


def brainstorming(results):
    open_models = load(results, TOPIC, "topic-matrix-aggregate")["cells"]
    checkpoint = load(results, TOPIC, "matrix-matched-300-aggregate")["contrasts"]
    frontier = load(results, TOPIC, "frontier-matched-300-aggregate")["summary"]
    claude = load(results, "claude-brainstorming-20261127", "results")
    hosted = {key: load(results, TOPIC, f"{key}-shared-300-aggregate")["contrasts"]["300"]
              for key in ("deepseek", "gemma", "gpt")}
    gpt = load(results, "gpt-brainstorming-20261127", "results")
    rows = []

    for key, label in (("qwen", "Qwen"), ("mistral", "Mistral")):
        groups = {policy: [r for r in open_models if r["family"] == key
                           and r["policy"] == policy and r["checkpoint"] == 10]
                  for policy in ("standpoint", "single_sequence")}
        a, b = groups.values()
        assert len(a) == len(b) == 10
        assert all(r["output_tokens"] == 2560 for r in a + b)
        full = [average([r["full_positions"] for r in arm]) for arm in (a, b)]
        short = [checkpoint[f"{key}:{comparison}"]["full_advantage_pp"]
                 for comparison in ("single", "sequential")]
        rows.append((label, *full, subtract(*full), mean(r["input_tokens"] for r in a),
                     mean(r["input_tokens"] for r in b), *short))

    for short_name, key, label in (
        ("claude", "claude-sonnet-5-5", "Claude Sonnet 5.5"),
        ("deepseek", "deepseek-flash", "DeepSeek Flash"),
        ("opus", "claude-opus-5-5", "Claude Opus 5.5"),
        ("fable", "claude-fable-5-2", "Claude Fable 5.2"),
    ):
        data = load(results, f"{short_name}-brainstorming-20261127", "results")["table1"]
        assert data["model"] == key and data["all_pairs_generated_2560_each"]
        a, b = (data["means"][arm] for arm in ("independent", "sequential"))
        if short_name == "deepseek":
            d = hosted["deepseek"]["independent_minus_control_pp"]
            single, sequential = (d[arm]["full"] for arm in ("single", "sequential"))
        else:
            pair = frontier[key]
            single = subtract(pair["independent"]["full"], pair["single_call"]["full"])
            sequential = claude["table2"][key]["full_advantage_pp"]
        rows.append((label, a["full"], b["full"], data["full_advantage_pp"], a["input_tokens"],
                     b["input_tokens"], single, sequential))

    for label, source in (("GPT-6.1-Sol", hosted["gpt"]), ("GPT-6.2-Sol", gpt),
                          ("Gemma 4 31B", hosted["gemma"])):
        assert source.get("eligible_folds", [0, 1]) == [0, 1]
        d = source["independent_minus_control_pp"]
        rows.append((label, None, None, None, None, None, d["single"]["full"], d["sequential"]["full"]))
    return rows


def discussion(results):
    census = load(results, CENSUS, "rq-report")["comparisons"]
    split = load(results, "adaptive-exploration-20261123", "replay-aggregate")["cells"]
    selectors = ("random", "top_individual", "complementary")
    bounds = {(r["selector"], r["comparison"]): [r["mean_lower_pp"], r["mean_upper_pp"]]
              for r in census}
    rows = []
    for name, baseline, key in (
        ("Ordinary discussion", "Private continuation", "public_ordinary_minus_private"),
        ("Facilitated discussion", "Ordinary discussion", "public_facilitated_minus_ordinary"),
    ):
        rows.append((name, baseline, *(bounds[s, key] for s in selectors)))
    for baseline, key in (("Private continuation", "against_private"),
                          ("Ordinary discussion", "against_ordinary")):
        groups = [[r["equal_token_cap"][key] for r in split if r["selector"] == s] for s in selectors]
        assert all(len(g) == 5 for g in groups)
        rows.append(("Split schedule", baseline, *(average(group) for group in groups)))
    return rows


def question_audit(results):
    initial = load(results, TRACK, "blinded-audit-aggregate")["matching_sensitivity"]
    solo_qwen = load(results, TRACK, "matched-start-audit-aggregate")
    solo_mistral = load(results, TRACK, "matched-start-mistral-aggregate")["comparisons"]["full_chunks:full"]
    by_model = {r["family"]: r["fold_pp"] for r in initial}
    qwen = sorted(solo_qwen["question_pp"], key=lambda r: r["fold"])
    mistral = sorted(solo_mistral["by_question"], key=lambda r: r["fold"])
    rows = []
    for fold in range(5):
        assert qwen[fold]["fold"] == mistral[fold]["fold"] == fold
        b = mistral[fold]
        value = b.get("difference_pp") or average([r["difference_pp"] for r in b["replicates"]])
        rows.append((str(fold + 1), by_model["qwen"][fold], by_model["mistral"][fold],
                     qwen[fold]["difference_pp"], value))
    rows.append(("Mean", *(average([r[i] for r in rows]) for i in range(1, 5))))
    return rows


def accumulation(results):
    source = load(results, TOPIC, "plot-initial-accumulation")
    if source["questions"] != 5 or source["units"] != 279:
        raise ValueError("Unexpected reference frame for the accumulation figure")
    rows = source["curves"]
    if [r["agents"] for r in rows] != [1, 2, 5, 10, 16, 32]:
        raise ValueError("Unexpected population sizes")
    return rows


def interval(bounds, signed=False):
    if bounds is None:
        return r"\textemdash"
    values = [f"{x:+.2f}" if signed else f"{x:.2f}" for x in bounds]
    values = [v.replace("-0.00", "0.00") for v in values]
    return f"${values[0]}$" if values[0] == values[1] else f"${values[0]}$ to ${values[1]}$"


def brainstorm_tex(rows):
    formatted = []
    for label, a, b, gain, input_a, input_b, single, sequential in rows:
        pair = r"\textemdash" if a is None else f"{interval(a)} / {interval(b)}"
        cost = r"\textemdash" if input_a is None else f"{input_a:,.0f} / {input_b:,.0f}"
        if label == "GPT-6.1-Sol":
            formatted.append(r"\addlinespace[2pt]")
        formatted.append(" & ".join((label, pair, interval(gain, True), cost,
                                     interval(single, True), interval(sequential, True))) + r" \\")
    return formatted


def discussion_tex(rows):
    formatted = []
    for index, (label, baseline, *bounds) in enumerate(rows):
        if index in (0, 2):
            heading = "Same number of updates" if index == 0 else "Same total token ceiling"
            if index:
                formatted.append(r"\addlinespace")
            formatted.append(r"\multicolumn{5}{@{}l}{\textit{" + heading + r"}} \\")
        formatted.append(" & ".join((label, baseline, *(interval(x) for x in bounds))) + r" \\")
    return formatted


def audit_tex(rows):
    return [" & ".join((label, *(interval(x) for x in bounds))) + r" \\" for label, *bounds in rows]


def save_table(output, name, columns, rows, latex):
    layouts = ROOT / "data" / "table-layout"
    template = (layouts / f"{name}.tex").read_text()
    (output / f"{name}.tex").write_text(template.replace("@@ROWS@@", "\n".join(latex(rows))))
    with (output / f"{name}.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([json.dumps(x) if isinstance(x, list) else x for x in row])


def build(results, output, figure):
    output.mkdir(parents=True, exist_ok=True)
    save_table(output, "brainstorming", ("model", "independent_recall_pct", "sequential_recall_pct",
               "matched_output_gain_pp", "independent_input_tokens", "sequential_input_tokens",
               "300_words_vs_single_pp", "300_words_vs_sequential_pp"), brainstorming(results), brainstorm_tex)
    save_table(output, "discussion", ("procedure", "baseline", "balanced_random_pp", "individual_pp",
               "coverage_based_pp"), discussion(results), discussion_tex)
    save_table(output, "question-audit", ("question", "initial_qwen_pp", "initial_mistral_pp",
               "continuation_qwen_pp", "continuation_mistral_pp"), question_audit(results), audit_tex)
    rows = accumulation(results)
    with (output / "coverage-accumulation.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    if figure:
        from .plot import accumulation as render
        render(rows, output / "coverage-accumulation")
