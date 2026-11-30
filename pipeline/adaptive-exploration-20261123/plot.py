"""Render the two budget comparisons from their exported development aggregates."""
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "results"
FIGURES = ROOT / "build/supplementary"
INK, TEAL, CORAL, GRID = "#183d48", "#235d6d", "#a64c3c", "#d5dde0"
MUTED, PALE = "#60727a", "#b6ccd1"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
    "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
    "pdf.fonttype": 42, "axes.axisbelow": True,
})


def load(path):
    return json.loads(path.read_text())


def axis_style(ax, direction):
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.grid(axis=direction, color=GRID, linewidth=.65)
    ax.tick_params(length=0, pad=5)


def heading(ax, s):
    ax.set_title(s, loc="left", fontsize=9.2, fontweight="bold", pad=9)


def interval(ax, lo, hi, row, color, linestyle="-"):
    if abs(hi - lo) < 1e-9:
        ax.plot(lo, row, "o", color=color, ms=4.0, zorder=4)
    else:
        ax.hlines(row, lo, hi, color=color, linestyles=linestyle, lw=1.9, zorder=4)
        ax.vlines((lo, hi), row-.075, row+.075, color=color, lw=1.2, zorder=4)


def save(fig, name):
    fig.savefig(FIGURES / (name + ".pdf"), facecolor="white")
    plt.close(fig)


def brainstorming():
    data = load(NOTES / "topic-coverage-20261123/topic-matrix-aggregate.json")
    assert not data["reserved_questions_opened"] and data["development_questions"] == 5
    cells = {(r["family"], r["policy"], r["fold"], r["repetition"]): r
             for r in data["cells"] if r["checkpoint"] == 10}
    fig, (recall, expenditure) = plt.subplots(1, 2, figsize=(6.35, 2.85),
                                               gridspec_kw={"width_ratios": (1, 1.25)})
    fig.subplots_adjust(left=.13, right=.97, top=.82, bottom=.28, wspace=.56)
    heading(recall, "Society vs. single agent")
    heading(expenditure, "Tokens actually used")
    for ax in (recall, expenditure):
        axis_style(ax, "x")
    recall.set(xlim=(-.3, 10), xticks=[0, 2, 4, 6, 8, 10],
               ylim=(1.55, -.55), yticks=[0, 1], yticklabels=["Qwen", "Mistral"],
               xlabel="Full-position recall gain (pp)")
    recall.axvline(0, color=INK, lw=.9)
    expenditure.set(xlim=(0, 17.15), xticks=[0, 4, 8, 12, 16], ylim=(3.6, -.6),
                    yticks=[0, 1, 2, 3], yticklabels=["Qwen society", "Qwen single",
                                                    "Mistral society", "Mistral single"],
                    xlabel="Tokens (thousands)")
    for i, family in enumerate(("qwen", "mistral")):
        pairs = [(cells[family, "standpoint", q, rep], cells[family, "single_sequence", q, rep])
                 for q in range(5) for rep in (1, 2)]
        assert all(r["output_tokens"] == 2560 for pair in pairs for r in pair)
        low = mean(a["full_positions"][0] - b["full_positions"][1] for a, b in pairs)
        high = mean(a["full_positions"][1] - b["full_positions"][0] for a, b in pairs)
        interval(recall, low, high, i, TEAL)
        label = f"+{low:.2f}" if abs(high - low) < 1e-8 else f"+{low:.2f} to +{high:.2f}"
        recall.annotate(label, ((low + high) / 2, i), xytext=(0, 9), textcoords="offset points",
                        ha="center", va="bottom", fontweight="bold", fontsize=8.2)
        for j in (0, 1):
            inputs = mean(pair[j]["input_tokens"] for pair in pairs) / 1000
            y = i * 2 + j
            expenditure.barh(y, inputs, height=.50, color=PALE, edgecolor=TEAL, linewidth=.48)
            expenditure.barh(y, 2.56, left=inputs, height=.50, color=TEAL)
            expenditure.text(inputs + 2.72, y, f"{inputs + 2.56:.1f}", va="center", fontsize=8)
    fig.legend(handles=[Patch(facecolor=PALE, edgecolor=TEAL, label="Input"),
                        Patch(facecolor=TEAL, label="Generated")],
               loc="lower right", bbox_to_anchor=(.94, .012), ncol=2, frameon=False, fontsize=8.2)
    save(fig, "brainstorming-budget")


def splitting():
    data = load(NOTES / "adaptive-exploration-20261123/replay-aggregate.json")
    assert not data["reserved_questions_opened"] and len(data["cells"]) == 15
    fig, (cost, recall) = plt.subplots(1, 2, figsize=(6.35, 3.03),
                                       gridspec_kw={"width_ratios": (1, 1.43)})
    fig.subplots_adjust(left=.105, right=.974, top=.84, bottom=.27, wspace=.63)
    heading(cost, "Cost of ten updates")
    heading(recall, "Coverage at a common budget")
    axis_style(cost, "y")
    axis_style(recall, "x")
    cells = data["cells"]
    selected = [c["ten_updates"] for c in cells if c["selector"] == "complementary"]
    costs = [mean(c["update_tokens"][i] for c in selected) / 1000 for i in (0, 2, 1)]
    cost.bar(range(3), costs, width=.59, color=[PALE, CORAL, TEAL],
             edgecolor=[TEAL, CORAL, TEAL], linewidth=.48)
    cost.set(ylim=(0, 19), yticks=[0, 5, 10, 15], ylabel="Tokens (thousands)",
             xticks=[0, 1, 2], xticklabels=["Private", "Split", "Discussion"])
    cost.tick_params(axis="x", labelsize=8.0)
    for i, value in enumerate(costs):
        cost.text(i, value + .52, f"{value:.1f}", va="bottom", ha="center", fontsize=8.3)
    labels = [("random", "Balanced\nrandom"), ("top_individual", "Individual\nranking"),
              ("complementary", "Coverage-based")]
    recall.set(xlim=(-14.4, 5.6), xticks=[-14, -10, -6, -2, 0, 4],
               ylim=(2.57, -.55), yticks=[0, 1, 2], yticklabels=[label for _, label in labels],
               xlabel="Change in full-position recall (pp)")
    recall.tick_params(axis="both", labelsize=8.2)
    recall.axvline(0, color=INK, lw=.9)
    for i, (selector, _) in enumerate(labels):
        rows = [r["equal_token_cap"] for r in cells if r["selector"] == selector]
        assert len(rows) == 5
        for field, offset, color, style in (
            ("against_private", -.16, CORAL, "-"),
            ("against_ordinary", .16, TEAL, "--"),
        ):
            lo, hi = (mean(r[field][k] for r in rows) for k in (0, 1))
            interval(recall, lo, hi, i + offset, color, style)
    fig.legend(handles=[Line2D([], [], color=CORAL, lw=1.9, label="Split vs. private"),
                        Line2D([], [], color=TEAL, lw=1.9, ls="--", label="Split vs. discussion")],
               loc="lower right", bbox_to_anchor=(.992, .007), ncol=2, frameon=False, fontsize=8.1)
    save(fig, "discussion-budget")


if __name__ == "__main__":
    (ROOT / "build/supplementary").mkdir(parents=True, exist_ok=True)
    brainstorming()
    splitting()
