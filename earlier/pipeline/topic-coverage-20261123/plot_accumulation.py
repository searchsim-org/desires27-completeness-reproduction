"""Visualize the existing initial-answer pool with matched-label coverage bounds."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "output/figures"
SOURCE = ROOT / "results/topic-coverage-20261123/plot-initial-accumulation.json"
DATA = json.loads(SOURCE.read_text())
ROWS = DATA["curves"]
assert [r["agents"] for r in ROWS] == [1, 2, 5, 10, 16, 32]
assert DATA["questions"] == 5 and DATA["units"] == 279
INK, TEAL, MIST, RULE, ASH = "#183d48", "#235d6d", "#d7e6e7", "#d5dde0", "#edf0f1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
                     "pdf.fonttype": 42, "hatch.linewidth": .55})


def bounds():
    lo = [100 * r["lower"] for r in ROWS]
    hi = [100 * r["upper"] for r in ROWS]
    assert all(0 <= a <= b <= 100 for a, b in zip(lo, hi))
    return lo, hi


def save(fig, stem):
    for ext in ("pdf", "png"):
        fig.savefig(FIGURES / f"{stem}.{ext}", facecolor="white", dpi=200)
    plt.close(fig)


def growth():
    fig, ax = plt.subplots(figsize=(6, 2.48))
    fig.subplots_adjust(left=.14, right=.965, top=.94, bottom=.245)
    lo, hi = bounds()
    x = [r["generation_tokens"] / 1000 for r in ROWS]
    ax.set(xlim=(0, 9.1), ylim=(0, 100), xticks=[0, 2, 4, 6, 8], yticks=[0, 25, 50, 75, 100],
           xlabel="Input + output tokens (thousands)", ylabel="Reference positions covered (%)")
    ax.grid(axis="y", color=RULE, linewidth=.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines["left"].set_color(RULE)
    ax.spines["bottom"].set_color(RULE)
    ax.tick_params(length=2.5, color=RULE)
    ax.fill_between(x, lo, hi, color=MIST)
    ax.plot(x, lo, color=TEAL, marker="o", markersize=3.5, linewidth=1.5)
    ax.plot(x, hi, color=TEAL, marker="o", markersize=3.3, markerfacecolor="white",
            linewidth=.9, linestyle="--")
    for i, (xi, n) in enumerate(zip(x, (1, 2, 5, 10, 16, 32))):
        if n not in (1, 5, 10, 32):
            continue
        anchor = (xi, hi[i])
        dx = -5 if n == 32 else 7 if n == 1 else 1
        ha = "right" if n == 32 else "left" if n == 1 else "center"
        text = f"{n} {'answer' if n == 1 else 'answers'}"
        if n == 32:
            text += f"  ·  {lo[i]:.0f}% matched"
        ax.annotate(text, anchor, xytext=(dx, 12 if n == 1 else 8), textcoords="offset points", ha=ha,
                    va="bottom", fontsize=8.35)
    ax.text(8.62, 99, "Full reference set", ha="right", va="bottom", color=INK,
            fontsize=7.7, clip_on=False)
    ax.legend(handles=[Patch(facecolor=MIST, edgecolor="none",
                             label="Range from unresolved matches")],
              frameon=False, loc="lower right", fontsize=7.9, borderaxespad=.2)
    save(fig, "completeness-topic-accumulation-curve")


def ledger():
    fig, ax = plt.subplots(figsize=(6, 2.25))
    fig.subplots_adjust(left=.12, right=.974, top=.82, bottom=.25)
    lo, hi = bounds()
    x = list(range(len(ROWS)))
    ax.set(xlim=(-.55, len(x)-.45), ylim=(0, 100), yticks=[0, 25, 50, 75, 100],
           ylabel="Reference positions (%)", xlabel="Independent agents · total tokens")
    ax.set_xticks(x, [f"{r['agents']} · {r['generation_tokens']/1000:.2f}k" for r in ROWS])
    ax.tick_params(axis="x", length=0, pad=5, labelsize=8.5)
    ax.tick_params(axis="y", length=2.5, color=RULE)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(RULE)
    ax.grid(axis="y", color=RULE, linewidth=.55)
    ax.set_axisbelow(True)
    for i, (a, b) in enumerate(zip(lo, hi)):
        ax.bar(i, a, width=.55, color=TEAL)
        ax.bar(i, b-a, bottom=a, width=.55, color=MIST, edgecolor="#64878b",
               linewidth=0, hatch="///")
        ax.bar(i, 100-b, bottom=b, width=.55, color=ASH)
        ax.text(i, a-3, f"{a:.0f}%", ha="center", va="top", color="white", fontsize=8)
        if i == len(x)-1:
            ax.text(i, (a+b)/2, f"{b-a:.0f}%", ha="center", va="center", fontsize=8,
                    bbox={"facecolor": MIST, "edgecolor": "none", "pad": 1})
            ax.text(i, (b+100)/2, f"{100-b:.0f}%", ha="center", va="center", fontsize=8,
                    fontweight="bold")
    patches = [Patch(color=TEAL, label="Full match"),
               Patch(facecolor=MIST, edgecolor="#64878b", linewidth=0, hatch="///", label="Unresolved"),
               Patch(color=ASH, label="No full match")]
    fig.legend(handles=patches, loc="upper center", ncol=3, frameon=False,
               bbox_to_anchor=(.55, .995), fontsize=8.5, handlelength=1.4)
    stem = "completeness-topic-accumulation-ledger"
    fig.savefig(ROOT / "build/supplementary/coverage-accumulation.pdf", facecolor="white")
    save(fig, stem)


if __name__ == "__main__":
    (ROOT / "build/supplementary").mkdir(parents=True, exist_ok=True)
    growth()
    ledger()
