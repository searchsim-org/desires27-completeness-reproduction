"""Plot completed deliberation and budget comparisons from exported aggregates."""
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "results"
archive = json.loads((NOTES / "topic-coverage-20261123/archive-union-aggregate.json").read_text())
replay = json.loads((NOTES / "adaptive-exploration-20261123/replay-aggregate.json").read_text())
assert archive["questions"] == 5 and archive["groups"] == 60 and archive["initial_grades_shared_by_conditions"]
assert len(replay["cells"]) == 15 and not replay["reserved_questions_opened"]
TEAL, CORAL = "#235d6d", "#a64c3c"
INK, GRID = "#183d48", "#d5dde0"
ROWS = [("random", "Balanced random"), ("top_individual", "Individual ranking"),
        ("complementary", "Coverage-based")]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.3, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
                     "pdf.fonttype": 42})


def setup(ax, title, limits, ticks, show_scale):
    ax.set_title(title, fontsize=8.8, fontweight="bold", pad=8)
    ax.set(xlim=(-.47, 2.47), ylim=limits, yticks=ticks)
    ax.set_xticks(range(3), ["Balanced\nrandom", "Individual\nranking", "Coverage-\nbased"])
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="y", length=0, pad=4, labelleft=show_scale)
    ax.tick_params(axis="x", length=0, pad=4, labelsize=7.8)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=.6)
    ax.axhline(0, color=INK, linewidth=.85)


def draw(ax, x, low, high, color, marker):
    if high - low > 1e-8:
        ax.vlines(x, low, high, color=color, linewidth=1.5, zorder=5)
        ax.hlines((low, high), x-.055, x+.055, color=color, linewidth=1, zorder=5)
    else:
        ax.plot(x, low, marker=marker, color=color, markersize=4.4, zorder=5)


fig, axes = plt.subplots(2, 2, figsize=(6.1, 4.52))
fig.subplots_adjust(left=.16, right=.98, top=.84, bottom=.185, wspace=.19, hspace=1.11)
fig.text(.16, .944, "Same number of updates", fontsize=10, fontweight="bold")
fig.text(.16, .506, "Same total token ceiling", fontsize=10, fontweight="bold")
fig.text(.035, .51, "Change in cumulative position coverage (percentage points)",
         rotation=90, va="center", ha="center", fontsize=8.3)

for j, (contrast, title) in enumerate((
    ("ordinary_minus_private", "Discussion vs. private"),
    ("facilitated_minus_ordinary", "Facilitated vs. ordinary"),
)):
    ax = axes[0, j]
    setup(ax, title, (-4.0, 2.0), [-4, -3, -2, -1, 0, 1, 2], j == 0)
    for i, (roster, _) in enumerate(ROWS):
        for metric, offset, color, marker in (("full", -.12, TEAL, "o"),
                                              ("substantive", .12, CORAL, "D")):
            low, high = archive["contrasts_pp"][metric][roster][contrast]["mean"]
            draw(ax, i + offset, low, high, color, marker)

for j, (contrast, title) in enumerate((
    ("against_private", "Split vs. private"),
    ("against_ordinary", "Split vs. discussion"),
)):
    ax = axes[1, j]
    setup(ax, title, (-14.5, 6), [-14, -10, -6, -2, 0, 4], j == 0)
    for i, (roster, _) in enumerate(ROWS):
        cells = [r["equal_token_cap"][contrast] for r in replay["cells"] if r["selector"] == roster]
        assert len(cells) == 5
        low, high = [mean(c[k] for c in cells) for k in (0, 1)]
        draw(ax, i, low, high, TEAL, "o")

fig.legend(handles=[Line2D([], [], linestyle="none", marker="o", color=TEAL, label="Full matches"),
                    Line2D([], [], linestyle="none", marker="D", color=CORAL, label="Full or partial matches")],
           loc="lower center", ncol=2, frameon=False, fontsize=8.5, bbox_to_anchor=(.56, .02))
fig.savefig(ROOT / "output/figures/completeness-discussion-intervals.pdf", facecolor="white")
