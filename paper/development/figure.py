import json
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import AutoMinorLocator, MaxNLocator

INK = "#183d48"
TEAL = "#227984"
RULE = "#d5dde0"
MUTED = "#65727c"
PALE = "#abbac1"
CMAP = mpl.colors.LinearSegmentedColormap.from_list(
    "exploration_time", ["#91c7c7", "#44999f", TEAL, "#235d6d", INK]
)


def load(path):
    data = json.loads(path.read_text())
    assert data["raw_text_exported"] is False
    assert all(
        not {"text", "prompt", "reference", "embedding"} & p.keys()
        for p in data["points"]
    )
    return data


def frame(ax, title, limits):
    ax.set_title(title, fontsize=10.4, weight="bold", pad=9)
    ax.set(xlim=limits[0], ylim=limits[1], aspect="equal", adjustable="box")
    ax.set_axisbelow(True)
    ax.grid(which="major", color=RULE, linewidth=0.55)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(MaxNLocator(5))
        axis.set_minor_locator(AutoMinorLocator(2))
    ax.tick_params(which="major", direction="out", length=2.7, width=0.6, pad=3.2)
    ax.tick_params(which="minor", direction="out", length=1.2, width=0.44)


def bounds(points):
    xy = np.array([(p["x"], p["y"]) for p in points])
    lo, hi = xy.min(0), xy.max(0)
    mid = (lo + hi) / 2
    half = 0.548 * (hi - lo).max()
    return tuple((v - half, v + half) for v in mid)


def xy(points):
    return [p["x"] for p in points], [p["y"] for p in points]


import math
from statistics import mean

here = Path(__file__).resolve().parent / "data"
out = here.parents[2] / "build/paper"
out.mkdir(parents=True, exist_ok=True)
methods = {
    "ordinary": "Ordinary discussion",
    "facilitated": "Facilitated discussion",
    "recent": "Shared recent replies",
    "fixed-aspects": "Fixed aspect order",
    "gap-directed": "Gap-directed moderation",
    "running-list": "Society with a running list",
    "fixed-peer": "Fixed peer rotation",
    "consultation": "Selective peer consultation",
    "critique": "Peer critique with shared memory",
    "private": "Private revision",
    "gemma4-31b-it": "One agent (Gemma)",
    "qwen38-27b": "One agent (Qwen)",
}
mpl.rcParams.update(
    {
        "font.size": 9,
        "pdf.fonttype": 42,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
    }
)
norm = mpl.colors.Normalize(1, 32)


def validate(refs, extra):
    results = json.loads((here / "results.json").read_text())
    groups = [[p for p in refs if p["question"] == q] for q in range(1, 13)]
    assert len(refs) == results["reference_positions"] and all(groups)
    assert methods.keys() == results["methods"].keys()
    for key, result in results["methods"].items():
        assert sum(key in p["matches"] for p in extra) == result["additional_positions"]
        for t, expected in result["mean_recall_by_turn"].items():

            def covered(p):
                hit = p["matches"].get(key)
                return p["initial"] == 2 or bool(
                    hit and hit["grade"] == 2 and hit["turn"] <= int(t)
                )

            assert math.isclose(
                mean(mean(map(covered, group)) for group in groups), expected
            )


def compact_map(refs, extra, combined):
    keys = (
        "ordinary",
        "facilitated",
        "recent",
        "consultation",
        "private",
        "qwen38-27b",
    )
    warm = mpl.colors.LinearSegmentedColormap.from_list(
        "additional", ["#efba7c", "#c96534", "#732c20"]
    )
    fig, axes = plt.subplots(2, 3, figsize=(10, 5.72), sharex=True, sharey=True)
    fig.subplots_adjust(
        left=0.061, right=0.891, top=0.935, bottom=0.167, wspace=0.105, hspace=0.26
    )
    layers = []
    if combined:
        layers.append((extra, 2, "^", warm, 17, "Additional positions"))
    layers.extend(
        [
            (refs, 1, "D", CMAP, 23, "New partial match only"),
            (refs, 2, "o", CMAP, 33, "New full match"),
        ]
    )
    for ax, key in zip(axes.flat, keys, strict=True):
        frame(ax, methods[key], ((-37, 36), (-34, 43)))
        ax.set_aspect("auto")
        ax.set_xticks([-30, -15, 0, 15, 30])
        ax.set_yticks([-30, -15, 0, 15, 30])
        ax.minorticks_off()
        ax.set_title(methods[key], fontsize=12, weight="bold", pad=6)
        ax.grid(color="#dce4e7", linewidth=0.5)
        ax.scatter(*xy(refs), s=10, color=PALE, alpha=0.64, linewidths=0)
        for source, grade, marker, palette, size, label in layers:
            hits = [
                p for p in source if p["matches"].get(key, {}).get("grade") == grade
            ]
            colors = [palette(norm(p["matches"][key]["turn"])) for p in hits]
            ax.scatter(
                *xy(hits),
                s=size,
                marker=marker,
                facecolors="white" if marker == "D" else colors,
                edgecolors=colors
                if marker == "D"
                else (INK if marker == "o" else "#753d26"),
                linewidths={"D": 1.2, "o": 0.65, "^": 0.38}[marker],
            )
    scales = [(CMAP, "o"), (warm, "^")] if combined else [(CMAP, "o")]
    for i, (palette, symbol) in enumerate(scales):
        bar = fig.colorbar(
            mpl.cm.ScalarMappable(norm=norm, cmap=palette),
            cax=fig.add_axes([0.914 + i * 0.016, 0.275, 0.013, 0.50]),
            ticks=[1, 8, 16, 24, 32],
        )
        bar.outline.set_linewidth(0.4)
        if combined:
            bar.ax.plot(
                0.5,
                1.055,
                marker=symbol,
                color=palette(0.55),
                ms=6,
                transform=bar.ax.transAxes,
                clip_on=False,
            )
        if i + 1 == len(scales):
            bar.set_label("Turn when first expressed", fontsize=11, labelpad=6)
        else:
            bar.ax.tick_params(right=False, labelright=False)
    fig.text(0.476, 0.094, "t-SNE dimension 1", ha="center", fontsize=11)
    fig.text(0.002, 0.55, "t-SNE dimension 2", va="center", rotation=90, fontsize=11)
    handles = [
        Line2D([], [], ls="", marker="o", color=PALE, ms=5, label="Human reference")
    ]
    for _, _, marker, palette, _, label in reversed(layers):
        handles.append(
            Line2D(
                [],
                [],
                ls="",
                marker=marker,
                ms=7,
                label=label,
                mfc="white" if marker == "D" else palette(0.55),
                mec={"D": TEAL, "o": INK, "^": "#753d26"}[marker],
            )
        )
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=len(handles),
        frameon=False,
        fontsize=11,
        handletextpad=0.42,
        columnspacing=1.45,
        borderaxespad=0.28,
    )
    name = "coverage-map-compact" if combined else "reference-matches-compact"
    for ext in ("pdf", "png"):
        fig.savefig(
            out / f"{name}.{ext}", dpi=300, bbox_inches="tight", pad_inches=0.045
        )
    plt.close(fig)


if __name__ == "__main__":
    points = load(here / "positions.json")["points"]
    refs = [p for p in points if p["kind"] == "reference"]
    extra = [p for p in points if p["kind"] == "additional" and p["matches"]]
    validate(refs, extra)
    print(len(refs), len(extra))
    compact_map(refs, extra, True)
