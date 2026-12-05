"""Compose the paper figure from the checked position and random-draw aggregates."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "results/membership-direct-20261122"
OUTPUT = ROOT / "build/supplementary/membership-and-synthesis.pdf"
INK, MUTED, GRID = "#183d48", "#50666e", "#d5dde0"
RETAINED, INITIAL, FINAL = "#28616d", "#bac8ca", "#dca296"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "text.color": INK,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": INK,
    "pdf.fonttype": 42, "hatch.linewidth": .7,
})


def read_data():
    transitions = json.loads((NOTES / "coverage-transitions-aggregate.json").read_text())
    draws = json.loads((NOTES / "balanced-random-aggregate.json").read_text())
    assert transitions["folds"] == draws["folds"] == 5
    assert transitions["runs_per_fold"] == draws["runs_per_question"] == 2
    assert draws["new_random_draws_per_question"] == 3
    rows = transitions["shares_pp"]
    final = {k: record["mean"] for k, record in draws["full_recall_pct"].items()}
    for roster, parts in rows.items():
        for stage, unique in (("initial_coverage", "initial_only"), ("final_coverage", "final_only")):
            assert all(abs(v - (both + only)) < 1e-9 for v, both, only in
                       zip(parts[stage], parts["both"], parts[unique]))
        assert all(abs(a - b) < 1e-9 for a, b in zip(parts["final_coverage"], final[roster]))
    return rows


def paired_bars(axis, rows):
    axis.spines[["top", "right"]].set_visible(False)
    for spine in axis.spines.values():
        spine.set_color(GRID)
    axis.tick_params(length=2.5, color=MUTED, pad=3)
    axis.set_axisbelow(True)

    axis.grid(axis="y", color=GRID, linewidth=.55)
    axis.set(xlim=(-.46, 3.44), ylim=(0, 24.5), yticks=[0, 5, 10, 15, 20],
             ylabel="Full-position recall (%)")
    axis.yaxis.labelpad = 4
    positions, labels = [], []
    for ix, (roster, name) in enumerate([
        ("top_individual", "Individual ranking"), ("complementary", "Coverage-based selection"),
        ("random", "Original random roster"),
    ]):
        center = ix * 1.49
        pair = rows[roster]
        assert pair["both"][0] == pair["both"][1]
        retained = pair["both"][0]
        for offset, stage, unique, shade, hatch in (
            (-.24, "initial", "initial_only", INITIAL, None),
            (.24, "final", "final_only", FINAL, "////"),
        ):
            x = center + offset
            total = pair[stage + "_coverage"]
            positions.append(x)
            labels.append(stage.capitalize())
            axis.bar(x, retained, width=.36, color=RETAINED)
            axis.bar(x, pair[unique][0], bottom=retained, width=.36, color=shade,
                     edgecolor=INK if hatch else "none", hatch=hatch, linewidth=.0)
            low, high = total
            value = f"{low:.2f}"
            if high - low > 1e-8:
                axis.vlines(x, low, high, color=INK, linewidth=1.3, zorder=5)
                axis.hlines((low, high), x-.055, x+.055, color=INK, linewidth=.8)
                value += f"–{high:.2f}"
            axis.text(x, high+.47, value, ha="center", va="bottom", fontsize=8.1)
        axis.text(center, -.21, name, transform=axis.get_xaxis_transform(),
                  ha="center", va="top", fontsize=8.7)
    axis.set_xlim(-.48, 3.46)
    axis.set_xticks(positions, labels, fontsize=8.4)
    axis.tick_params(axis="x", length=0)


def draw():
    rows = read_data()
    fig, axis = plt.subplots(figsize=(6.0, 2.42))
    fig.subplots_adjust(left=.111, right=.982, top=.90, bottom=.31)
    paired_bars(axis, rows)
    legend = [
        Patch(facecolor=RETAINED, label="Expressed at both stages"),
        Patch(facecolor=INITIAL, label="Initial only"),
        Patch(facecolor=FINAL, edgecolor=INK, hatch="////", linewidth=0, label="Final only"),
    ]
    fig.legend(handles=legend, ncol=3, loc="lower center", bbox_to_anchor=(.52, .012),
               frameon=False, fontsize=8.2, handlelength=1.3, columnspacing=1.7)
    fig.savefig(OUTPUT, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    (ROOT / "build/supplementary").mkdir(parents=True, exist_ok=True)
    draw()
