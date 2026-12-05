"""Render a review prototype from the remote map and the matched baseline aggregate."""
from study_prompts import prompt as _prompt
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "results"
MAP = NOTES / "adaptive-exploration-20261123/perspective-map-aggregate.json"
OVERLAP = NOTES / "adaptive-exploration-20261123/perspective-overlap-aggregate.json"
MATRIX = NOTES / "topic-coverage-20261123/topic-matrix-aggregate.json"
OUTPUT = ROOT / "output/figures/completeness-perspective-map"
INK, TEAL, CORAL, MUTED, PALE = "#183d48", "#227984", "#b3533f", "#65727c", "#abbac1"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                     "text.color": INK, "pdf.fonttype": 42})

MARKS = {
    "neither": dict(marker="o", facecolors="none", edgecolors=PALE, linewidths=.62, s=15),
    "varies": dict(marker="x", color=MUTED, linewidths=.86, s=20),
    "both": dict(marker="o", color=INK, linewidths=0, s=22),
    "single": dict(marker="^", color=CORAL, linewidths=0, s=27),
    "society": dict(marker="D", color=TEAL, linewidths=0, s=21),
}
LABELS = {"society": "Society only", "single": "Single only", "both": "Both",
          "neither": "Neither", "varies": "Varies or unresolved"}


def load(path):
    return json.loads(path.read_text())


def main():
    semantic = MAP.exists()
    data = load(MAP if semantic else OVERLAP)
    matrix = load(MATRIX)
    assert not data["raw_text_exported"]
    assert not matrix["reserved_questions_opened"]
    fig = plt.figure(figsize=(8.4, 4.25), facecolor="white")
    grid = fig.add_gridspec(2, 6, left=.104, right=.986, top=.798, bottom=.203,
                            width_ratios=(1, 1, 1, 1, 1, 1.65), wspace=.17, hspace=.25)
    fig.text(.105, .946, "Which positions did each approach recover?", fontsize=14, fontweight="bold")
    subtitle = (_prompt('adaptive-exploration-20261123', 'plot_perspectives.48.16')
                if semantic else _prompt('adaptive-exploration-20261123', 'plot_perspectives.49.33'))
    fig.text(.105, .882, subtitle, fontsize=8.8, color=MUTED)
    for i, (family, label) in enumerate((("qwen", "Qwen"), ("mistral", "Mistral"))):
        for q in range(1, 6):
            ax = fig.add_subplot(grid[i, q-1])
            ax.set(xlim=(-1.12, 1.12), ylim=(-1.12, 1.12), aspect="equal", xticks=[], yticks=[])
            for spine in ax.spines.values():
                spine.set(edgecolor="#d8e0e2", linewidth=.7)
            if i == 0:
                ax.set_title(f"Question {q}", fontsize=8.7, pad=5, color=INK)
            if q == 1:
                ax.text(-.085, .5, label, transform=ax.transAxes, va="center", ha="right",
                        fontsize=9.4, fontweight="bold")
            if semantic:
                for status, style in MARKS.items():
                    points = [p for p in data["points"] if p["question"] == q and p[family] == status]
                    ax.scatter([p["x"] for p in points], [p["y"] for p in points], **style)
            else:
                counts, = [r["counts"] for r in data["rows"] if r["question"] == q and r["family"] == family]
                states = [s for s in ("society", "single", "both", "varies", "neither")
                          for _ in range(counts.get(s, 0))]
                for status, style in MARKS.items():
                    positions = [i for i, state in enumerate(states) if state == status]
                    ax.scatter([i % 9 / 4 - 1 for i in positions], [1-i//9/4 for i in positions], **style)
        ax = fig.add_subplot(grid[i, 5])
        ax.set_axis_off()
        if i == 0:
            ax.text(.10, 1.03, "Full recall", transform=ax.transAxes, fontweight="bold", fontsize=8.3)
            ax.text(.72, 1.03, "Tokens", transform=ax.transAxes, fontweight="bold", fontsize=8.3)
        for ypos, policy, name, color in ((.68, "standpoint", "Society", TEAL),
                                          (.29, "single_sequence", "Single", CORAL)):
            records = [r for r in matrix["cells"] if (r["family"], r["policy"], r["checkpoint"])
                       == (family, policy, 10)]
            assert len(records) == 10 and all(r["output_tokens"] == 2560 for r in records)
            used = mean(r["input_tokens"] + r["output_tokens"] for r in records) / 1000
            lo, hi = [mean(r["full_positions"][i] for r in records) for i in (0, 1)]
            recall = f"{lo:.1f}%" if round(lo, 1) == round(hi, 1) else f"{lo:.1f}–{hi:.1f}%"
            ax.text(.10, ypos+.11, name, transform=ax.transAxes, fontsize=8.2, color=color)
            ax.text(.10, ypos-.07, recall, transform=ax.transAxes, fontsize=9.6, fontweight="bold")
            ax.text(.72, ypos-.07, f"{used:.1f}k", transform=ax.transAxes, fontsize=9.6, fontweight="bold")
    handles = []
    for category in ("society", "single", "both", "neither", "varies"):
        style = MARKS[category]
        color = style.get("color", style.get("edgecolors"))
        handles.append(Line2D([], [], linestyle="none", marker=style["marker"], ms=5,
                              markerfacecolor="none" if category == "neither" else color,
                              markeredgecolor=color, label=LABELS[category]))
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(.098, .094), ncol=5,
               fontsize=8.4, frameon=False, handletextpad=.35, columnspacing=1.22)
    fig.text(.105, .045, "Coverage classes require agreement across two runs. Both approaches generated 2,560 tokens per run.",
             fontsize=8.1, color=MUTED)
    output = OUTPUT.with_name(OUTPUT.name + "-tsne") if semantic else OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output.with_suffix(".pdf"))
    fig.savefig(output.with_suffix(".png"), dpi=185)
    plt.close(fig)


if __name__ == "__main__":
    main()
