"""Render the hosted-compiler benchmark from the recorded guest times."""
from io import BytesIO
import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
ENGINES = (("v8", "V8"), ("wtime", "wtime"), ("aot", "wtime-aot"))
INPUTS = ("maze", "sorting")
BUILD = (("base", "Before", "#64748b"), ("candidate", "After", "#087d73"))
TEXT = "#0f172a"
SECONDARY = "#475569"


def main():
    report = json.loads((HERE / "results.json").read_text())
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "svg.fonttype": "none",
        "svg.hashsalt": "hosted-publication-elision",
        "text.color": TEXT,
        "axes.labelcolor": SECONDARY,
        "xtick.color": SECONDARY,
        "ytick.color": TEXT,
    })
    fig, panels = plt.subplots(1, len(ENGINES), figsize=(10.5, 3.65), facecolor="white", sharey=True)
    fig.subplots_adjust(left=0.11, right=0.98, bottom=0.25, top=0.71, wspace=0.19)
    fig.text(0.035, 0.94, "Wasm-hosted Goose compiler", fontsize=17, weight="bold", va="top")
    fig.text(0.035, 0.855, "Guest time compiling two examples with the -O0 Wasm64 compiler",
             fontsize=10.5, color=SECONDARY, va="top")

    for ax, (engine, title) in zip(panels, ENGINES):
        samples = report["fixed"][engine]["levels"]["0"]
        values = {case: [median(samples[case][key]) / 1e6 for key, _, _ in BUILD] for case in INPUTS}
        maximum = max(max(row) for row in values.values())
        for group, case in enumerate(INPUTS):
            for index, (_, _, color) in enumerate(BUILD):
                value = values[case][index]
                y = 2 * group + 0.26 * (2 * index - 1)
                ax.barh(y, value, height=0.45, color=color, zorder=3)
                label = f"{value:,.1f}" if value < 100 else f"{value:,.0f}"
                ax.text(value + maximum * 0.025, y, label, fontsize=9, va="center")
        ax.set_title(title, fontsize=11, loc="left", weight="bold", pad=10)
        ax.set_xlim(0, maximum * 1.28)
        ax.set_ylim(2.75, -0.75)
        ax.set_yticks([0, 2], INPUTS, fontsize=10)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4, prune="upper"))
        ax.set_xlabel("Milliseconds", fontsize=9)
        ax.tick_params(length=0, axis="both", pad=6, labelsize=9)
        ax.grid(axis="x", color="#e2e8f0", zorder=0)
        for side in ax.spines.values():
            side.set_visible(False)

    handles = [Patch(facecolor=color, label=label) for _, label, color in BUILD]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.026, 0.035), ncols=2, frameon=False, fontsize=9)
    fig.text(0.97, 0.079, "Lower is faster. Scales differ by engine.", color=SECONDARY,
             fontsize=9, ha="right", va="center")
    svg = BytesIO()
    fig.savefig(svg, format="svg", metadata={
        "Title": "Wasm-hosted compiler guest time before and after removing unused lookups",
        "Description": "Median compile times from results.json for maze and sorting on V8, wtime, and wtime-aot.",
        "Date": None,
    })
    lines = svg.getvalue().splitlines()
    (HERE / "hosted_compile_time.svg").write_bytes(b"\n".join(line.rstrip() for line in lines) + b"\n")
    plt.close(fig)


if __name__ == "__main__":
    main()
