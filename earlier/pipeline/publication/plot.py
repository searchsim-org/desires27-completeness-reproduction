import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

INK, TEAL, MIST, RULE, ASH = "#183d48", "#235d6d", "#d7e6e7", "#d5dde0", "#edf0f1"
def accumulation(rows, output):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
                         "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
                         "pdf.fonttype": 42, "hatch.linewidth": .55})
    fig, ax = plt.subplots(figsize=(6, 2.25))
    fig.subplots_adjust(left=.12, right=.974, top=.82, bottom=.25)
    lo = [100 * row["lower"] for row in rows]
    hi = [100 * row["upper"] for row in rows]
    x = list(range(len(rows)))
    ax.set(xlim=(-.55, len(x)-.45), ylim=(0, 100), yticks=[0, 25, 50, 75, 100],
           ylabel="Reference positions (%)", xlabel="Independent agents · total tokens")
    ax.set_xticks(x, [f"{r['agents']} · {r['generation_tokens']/1000:.2f}k" for r in rows])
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
    for suffix in (".pdf", ".png"):
        fig.savefig(output.with_suffix(suffix), facecolor="white", dpi=200)
    plt.close(fig)
