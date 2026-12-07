"""Draw only the ten discussions with complete paired judgments and additions."""
from pathlib import Path
import csv
import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

here = Path(__file__).resolve().parent
out = here.parents[1] / "build" / "selection"
ink = "#183d48"
teal = "#227984"
gray = "#bfccd0"
mpl.rcParams.update(
    {
        "text.usetex": True,
        "font.family": "serif",
        "font.serif": ["Computer Modern Roman"],
        "font.size": 9,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.edgecolor": "#65727c",
        "axes.linewidth": 0.55,
        "text.color": ink,
        "xtick.color": ink,
        "ytick.color": ink,
        "axes.labelcolor": ink,
        "axes.axisbelow": True,
    }
)
cool = mpl.colors.LinearSegmentedColormap.from_list(
    "human", [(0, "#80bfc1"), (0.04, "#42939c"), (0.5, "#226779"), (1, "#102f40")]
)
warm = mpl.colors.LinearSegmentedColormap.from_list(
    "extra", ["#ffcc83", "#f29948", "#d46222", "#a93c12", "#6d2109"]
)


def draw(judge, rows):
    data = [r for r in rows if r["judge"] == judge]
    refs = {(r["question"], r["id"]) for r in data if r["type"] == "r"}
    assert len(refs) == 337 and len(set(q for q, k in refs)) == 10
    xy = lambda rr: np.array([(float(r["x"]), float(r["y"])) for r in rr]).T
    coords = xy(data)
    center = (coords.min(1) + coords.max(1)) / 2
    radius = np.ptp(coords, axis=1).max() * 0.54
    end = max(int(r["turn"] or 0) for r in data)
    norm = mpl.colors.Normalize(0, end)
    fig, axes = plt.subplots(1, 4, figsize=(6.44, 2.08), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.042, right=0.898, bottom=0.24, top=0.85, wspace=0.10)
    stats = []
    for ax, (group, method) in zip(
        axes, [(g, m) for g in ("random", "selected") for m in ("no-access", "access")]
    ):
        panel = [r for r in data if (r["membership"], r["method"]) == (group, method)]
        human = [r for r in panel if r["type"] == "r"]
        assert len(human) == 337 and {(r["question"], r["id"]) for r in human} == refs
        ax.set(
            xlim=center[0] + np.array([-radius, radius]),
            ylim=center[1] + np.array([-radius, radius]),
            aspect="equal",
        )
        ax.locator_params(nbins=3)
        ax.grid(lw=0.4, color="#d5dde0")
        ax.tick_params(length=2, labelsize=7.3, pad=2)
        ax.set_title(
            "Private revision" if method == "no-access" else "Discussion",
            fontsize=8.7,
            pad=3,
        )
        ax.scatter(*xy(human), s=4.6, c=gray, alpha=0.8, lw=0)
        for symbol, size in [("D", 8), ("o", 10), ("^", 13)]:
            hits = sorted(
                (r for r in panel if r["symbol"] == symbol),
                key=lambda r: int(r["turn"]),
            )
            if not hits:
                continue
            colors = (warm if symbol == "^" else cool)(
                norm([int(r["turn"]) for r in hits])
            )
            ax.scatter(
                *xy(hits),
                s=size,
                marker=symbol,
                facecolors="white" if symbol == "D" else colors,
                edgecolors=colors
                if symbol == "D"
                else ("#883715" if symbol == "^" else ink),
                lw=0.72 if symbol == "D" else 0.42,
            )
        full = [r for r in human if r["symbol"] == "o"]
        start = sum(r["turn"] == "0" for r in full)
        stats.append(
            [
                group,
                method,
                start,
                len(full) - start,
                len(full),
                sum(r["symbol"] == "^" for r in panel),
            ]
        )
    fig.canvas.draw()
    for i, title in [(0, "Members drawn at random"), (2, "Members selected for complementary answers")]:
        assert stats[i][2] == stats[i + 1][2]
        l = axes[i].get_position().x0
        r = axes[i + 1].get_position().x1
        fig.text((l + r) / 2, 0.972, title, ha="center", va="bottom", fontsize=10)
        fig.add_artist(
            Line2D(
                [l, r], [0.961, 0.961], transform=fig.transFigure, color=gray, lw=0.6
            )
        )
    box = axes[-1].get_position()
    ticks = list(range(0, end + 1, 10))
    if end - ticks[-1] >= 5:
        ticks.append(end)
    for i, cm in enumerate([cool, warm]):
        cb = fig.colorbar(
            mpl.cm.ScalarMappable(norm=norm, cmap=cm),
            cax=fig.add_axes([0.909 + 0.015 * i, box.y0, 0.009, box.height]),
            ticks=ticks if i else [],
        )
    cb.ax.tick_params(labelsize=7, length=2, pad=1)
    cb.set_label("Turn when first expressed", fontsize=8, labelpad=3)
    handles = [
        Line2D([], [], ls="", marker=m, mfc=f, mec=e, ms=z)
        for m, f, e, z in [
            ("o", gray, gray, 3.6),
            ("o", teal, ink, 5),
            ("D", "white", teal, 4.8),
            ("^", "#ed8639", "#883715", 5.6),
        ]
    ]
    fig.legend(
        handles,
        ["Reference perspective", "Full match", "Partial match only", "Additional perspective"],
        ncol=4,
        loc="lower center",
        bbox_to_anchor=(0.48, -0.07),
        fontsize=9,
        frameon=False,
        handletextpad=0.15,
        columnspacing=1.45,
    )
    for ext in ["pdf", "png"]:
        fig.savefig(
            out / f"exchange-{judge}.{ext}",
            dpi=260,
            bbox_inches="tight",
            pad_inches=0.03,
        )
    plt.close(fig)
    with (out / f"counts-{judge}.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["members", "method", "initial", "new", "total", "additional"])
        w.writerows(stats)


if __name__ == "__main__":
    out.mkdir(parents=True, exist_ok=True)
    with (here.parents[1] / "dataset/selection/map.csv").open() as f:
        rows = list(csv.DictReader(f))
    for j in ["gemma", "qwen"]:
        draw(j, rows)
