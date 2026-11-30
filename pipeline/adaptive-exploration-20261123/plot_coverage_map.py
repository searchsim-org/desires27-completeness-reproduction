"""Display paired perspective discovery and token use for the archival replay."""
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/adaptive-exploration-20261123/coverage-map-aggregate.json"
INK, RULE, MUTED = "#183d48", "#cbd8db", "#516770"
RAMP = LinearSegmentedColormap.from_list("coverage", ["#f3f7f7", "#98b9bf", "#174d5a"])
POLICIES = [("private", "Private only"), ("split", "Split schedule"),
            ("discussion", "Discussion only")]

plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "pdf.fonttype": 42})


def main():
    data = json.loads(DATA.read_text())
    rows = sorted((r for r in data["cells"] if r["selector"] == "complementary"),
                  key=lambda r: r["fold"])
    assert [r["fold"] for r in rows] == list(range(5))
    assert not data["reserved_questions_opened"]

    fig = plt.figure(figsize=(6, 3.05))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    ax.text(.97, .925, "New full matches (% of reference positions)", ha="right",
            fontsize=9.0, fontweight="bold")
    centers = (.468, .67, .873)
    ax.text(.035, .817, "Question", fontsize=8.3, fontweight="bold", va="center")
    ax.text(.255, .817, "Token ceiling", fontsize=8.3, fontweight="bold", ha="center", va="center")
    for x, (_, label) in zip(centers, POLICIES):
        ax.text(x, .817, label, fontsize=8.3, fontweight="bold", ha="center", va="center")

    row_step = .111
    vmax = max(row[policy]["shares"][1] for row in rows for policy, _ in POLICIES)
    assert vmax > 0
    for i, row in enumerate(rows):
        y = .704 - i * row_step
        ax.text(.065, y, str(i + 1), fontsize=9, va="center")
        ax.text(.255, y, f"{row['ceiling']:,}", fontsize=8.8, ha="center", va="center", color=MUTED)
        for x, (policy, _) in zip(centers, POLICIES):
            value = row[policy]["shares"][1]
            assert 0 <= value <= 100
            ax.add_patch(Rectangle((x-.094, y-.047), .188, .094,
                                   facecolor=RAMP(value / vmax), linewidth=0))
            ax.text(x, y, f"{value:.1f}", fontsize=9.15, ha="center", va="center",
                    color="white" if value / vmax >= .78 else "#0c2027")

    ax.hlines(.197, .035, .968, color=RULE, lw=.75)
    ax.text(.035, .14, "Mean updates", fontsize=8.4, va="center")
    ax.text(.035, .067, "Mean tokens used", fontsize=8.4, va="center")
    for x, (policy, _) in zip(centers, POLICIES):
        turns = mean(r[policy]["turns"] for r in rows)
        tokens = mean(r[policy]["update_tokens"] for r in rows)
        ax.text(x, .14, f"{turns:g}" if turns == int(turns) else f"{turns:.1f}",
                fontsize=8.8, ha="center", va="center")
        ax.text(x, .067, f"{tokens:,.0f}", fontsize=8.8, ha="center", va="center")

    fig.savefig(ROOT / "build/supplementary/discussion-coverage.pdf", facecolor="white")
    fig.savefig(ROOT / "output/figures/completeness-discussion-coverage.png", facecolor="white", dpi=220)


if __name__ == "__main__":
    (ROOT / "build/supplementary").mkdir(parents=True, exist_ok=True)
    main()
