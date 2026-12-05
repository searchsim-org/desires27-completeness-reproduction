from pathlib import Path
import csv
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

here = Path(__file__).resolve().parent
out = here / "build"
out.mkdir(exist_ok=True)
methods = ["no-access", "access", "gemma4-31b-it", "qwen38-27b"]
names = ["Private revision", "Sharing replies", "One Gemma agent", "One Qwen agent"]
ink, teal, orange, gray = "#183d48", "#227984", "#b55736", "#abbac1"
mpl.rcParams.update(
    {
        "font.size": 9,
        "text.usetex": True,
        "font.family": "serif",
        "font.serif": ["Computer Modern Roman"],
        "axes.linewidth": 0.55,
        "xtick.major.width": 0.5,
        "ytick.major.width": 0.5,
        "text.color": ink,
        "axes.labelcolor": ink,
        "xtick.color": ink,
        "ytick.color": ink,
        "axes.edgecolor": "#65727c",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "grid.color": "#d5dde0",
        "grid.linewidth": 0.45,
        "pdf.fonttype": 42,
    }
)


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(
            out / f"{name}.{ext}", dpi=240, bbox_inches="tight", pad_inches=0.03
        )
    plt.close(fig)


with (here.parent / "results/comparisons.csv").open() as source:
    rows = list(csv.DictReader(source))


def estimates(model, judge):
    data = {}
    for r in rows:
        if (r["subset"], r["limit"], r["judge"], r["metric"]) != (
            "all",
            "size",
            judge,
            "full",
        ) or not r["a"].startswith(model + " independent "):
            continue
        assert int(r["paired"]) == 300
        for k in "ab":
            n = int(r[k].split()[-1])
            bounds = [float(r[k + "_total_" + b]) for b in ("low", "high")]
            assert data.setdefault(n, bounds) == bounds
    assert sorted(data) == [1, 2, 4, 8, 16]
    return np.array([data[n] for n in sorted(data)]).T


def membership():
    fig, ax = plt.subplots(figsize=(3.27, 1.75))
    fig.subplots_adjust(left=0.15, right=0.98, bottom=0.23, top=0.97)
    x = np.array([1, 2, 4, 8, 16])
    ax.set(xlim=(0.4, 20.9), ylim=(0, 17), xticks=x, yticks=[0, 4, 8, 12, 16])
    ax.spines["bottom"].set_bounds(0.4, 16)
    ax.spines["left"].set_bounds(0, 16)
    ax.tick_params(length=2.2, pad=2, labelsize=8)
    for y in [4, 8, 12, 16]:
        ax.hlines(y, 0.4, 16, color="#dbe2e4", lw=0.45, zorder=0)
    for judge, color in [("gemma", teal), ("qwen", orange)]:
        curves = []
        for model, marker in [("qwen38-27b", "s"), ("gemma4-31b-it", "o")]:
            lo, hi = estimates(model, judge)
            curves.append(lo[-1])
            ax.fill_between(x, lo, hi, color=color, alpha=0.13, lw=0)
            ax.plot(
                x,
                lo,
                color=color,
                lw=1,
                ls="--" if marker == "s" else "-",
                marker=marker,
                ms=5.2 if marker == "s" else 3.1,
                mec=color,
                mew=0.82,
                mfc="white" if marker == "s" else color,
            )
        ax.text(
            16.65,
            np.mean(curves),
            judge.title(),
            color=color,
            va="center",
            fontsize=8.8,
        )
    ax.set_ylabel(r"Full recall (\%)", labelpad=4)
    ax.set_xlabel("Number of members", labelpad=3)
    ax.legend(
        [
            Line2D([], [], color=ink, lw=1, marker="o", ms=3.2),
            Line2D([], [], color=ink, lw=1, ls="--", marker="s", mfc="white", ms=4.4),
        ],
        ["Gemma answers", "Qwen answers"],
        loc="lower right",
        bbox_to_anchor=(0.99, 0.015),
        frameon=False,
        fontsize=8,
        handlelength=1.9,
        handletextpad=0.5,
        labelspacing=0.28,
        borderaxespad=0,
    )
    save(fig, "membership")


def single_agent():
    lines = []
    for model in ["gemma4-31b-it", "qwen38-27b"]:
        for judge in ["gemma", "qwen"]:
            cells = ["Gemma" if model.startswith("gemma") else "Qwen", judge.title()]
            for baseline in ["one_reply", "across_turns"]:
                (r,) = [
                    r
                    for r in rows
                    if r["subset"] == "all"
                    and r["limit"] == "tokens"
                    and r["metric"] == "full"
                    and r["a"] == model + " independent"
                    and r["b"] == model + " " + baseline
                    and r["judge"] == judge
                ]
                assert int(r["paired"]) == 300
                cells.append(
                    f"${float(r['ci_low']):.2f}$ to ${float(r['ci_high']):.2f}$"
                )
            lines.append(" & ".join(cells) + r" \\")
    header = r"""\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}llrr@{}}
\toprule
Answers & Judge & One reply & Several replies \\
\midrule
"""
    footer = r"""\bottomrule
\end{tabular*}"""
    (out / "single-agent.tex").write_text(
        header + "\n".join(lines) + "\n" + footer + "\n"
    )


def draw(filename, name):
    xy = {}
    hits = {m: {} for m in methods}
    with filename.open() as source:
        for row in csv.DictReader(source):
            k = row["question"], row["type"], row["id"]
            point = float(row["x"]), float(row["y"])
            assert xy.setdefault(k, point) == point
            if row["symbol"]:
                hits[row["method"]][k] = row["symbol"], int(row["turn"])
    coords = np.array(list(xy.values()))
    fig, axes = plt.subplots(1, 4, figsize=(7.55, 2.29), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.039, right=0.893, bottom=0.245, top=0.91, wspace=0.105)
    cm = mpl.colors.LinearSegmentedColormap.from_list(
        "turn", [(0, "#80bfc1"), (0.04, "#42939c"), (0.5, "#226779"), (1, "#102f40")]
    )
    warm = mpl.colors.LinearSegmentedColormap.from_list(
        "additional", ["#ffcc83", "#f29948", "#d46222", "#a93c12", "#6d2109"]
    )
    last = max(t for h in hits.values() for s, t in h.values())
    norm = mpl.colors.Normalize(0, last)
    lo = coords.min(0)
    hi = coords.max(0)
    mid = (lo + hi) / 2
    half = max(hi - lo) * 0.54
    for ax, m, title in zip(axes, methods, names):
        ax.set_title(title, fontsize=10.1, pad=5.5)
        ax.set(
            xlim=mid[0] + np.array([-half, half]),
            ylim=mid[1] + np.array([-half, half]),
            xticks=[-20, 0, 20],
            yticks=[-20, 0, 20],
            aspect="equal",
        )
        ax.grid(lw=0.43)
        ax.tick_params(labelsize=8.3, length=2, pad=2)
        reference = [k for k in xy if k[1] == "r"]
        ax.scatter(
            *np.array([xy[k] for k in reference]).T, s=6.5, c="#bfccd0", alpha=0.8, lw=0
        )
        for marker in ["D", "o", "^"]:
            sel = sorted(
                [k for k, (s, t) in hits[m].items() if s == marker],
                key=lambda k: hits[m][k][1],
            )
            col = (warm if marker == "^" else cm)(norm([hits[m][k][1] for k in sel]))
            ax.scatter(
                *np.array([xy[k] for k in sel]).T,
                s={"D": 11, "o": 14, "^": 19}[marker],
                marker=marker,
                facecolors="white" if marker == "D" else col,
                edgecolors=col
                if marker == "D"
                else ("#883715" if marker == "^" else ink),
                lw={"D": 0.88, "o": 0.5, "^": 0.95}[marker],
            )
    fig.canvas.draw()
    bounds = axes[-1].get_position()
    ticks = [0] + list(range(10, last + 1, 10))
    if last - ticks[-1] >= 5:
        ticks.append(last)
    for i, palette in enumerate([cm, warm]):
        cb = fig.colorbar(
            mpl.cm.ScalarMappable(norm=norm, cmap=palette),
            cax=fig.add_axes([0.908 + i * 0.015, bounds.y0, 0.010, bounds.height]),
            ticks=ticks if i else [],
        )
    cb.ax.tick_params(labelsize=8.3, length=2, pad=2)
    cb.set_label("Turn when first expressed", fontsize=9.3, labelpad=4)
    handles = [
        Line2D([], [], ls="", marker=s, mfc=f, mec=e, ms=z)
        for s, f, e, z in [
            ("o", "#bfccd0", "#bfccd0", 3.7),
            ("o", teal, ink, 5.2),
            ("D", "white", teal, 4.9),
            ("^", "#ed8639", "#883715", 5.7),
        ]
    ]
    fig.legend(
        handles,
        [
            "Human reference",
            "Full match",
            "Partial match only",
            "Additional position",
        ],
        ncol=4,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.009),
        fontsize=9.5,
        frameon=False,
        handletextpad=0.2,
        columnspacing=1.6,
    )
    save(fig, name)


if __name__ == "__main__":
    import sys

    data = Path(sys.argv[1]) if len(sys.argv) > 1 else here
    membership()
    single_agent()
    draw(data / "map.csv", "exchange")
    draw(data / "map-gemma.csv", "exchange-gemma")
