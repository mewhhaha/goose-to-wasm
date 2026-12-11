#!/usr/bin/env python3
"""Render the README's everyday build timings from the dated reports."""

import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, StrMethodFormatter


BENCH = Path(__file__).resolve().parent
NATIVE = BENCH / "results/2026-12-07/v2026.5-benchmarks/dev_and_runtime.json"
HOSTED = BENCH / "results/2026-12-11/compiler-front-end/repeat.json"
EXAMPLES = ("squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting")
HOSTED_EXAMPLES = ("maze", "sorting")
NATIVE_SERIES = (
    ("upstream_v2026_5_build_o2", "Upstream Goose v2026.5", "#b4533c"),
    ("goosew_unprof_aot_x64_o2", "wtime-aot x64", "#1e3a5f"),
    ("goosew_unprof_wasm_o2", "Direct Wasm", "#0f766e"),
)
ENGINES = (("v8", "V8"), ("wtime", "wtime"), ("aot", "wtime-aot"))
HOSTED_BUILDS = (("0", "Compiler built at -O0", "#0f766e"), ("2", "Compiler built at -O2", "#1e3a5f"))


def plot(ax, names, series):
    width = 0.76 / len(series)
    maximum = max(max(values) for _, _, values in series)
    ax.set_ylim(0, maximum * 1.27)
    ax.set_xticks(range(len(names)), names)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#e2e8f0", linewidth=0.8)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#94a3b8")
    ax.tick_params(length=0, pad=5, labelsize=9)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4, prune="upper"))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    for index, (label, color, values) in enumerate(series):
        offset = (index - (len(series) - 1) / 2) * width
        bars = ax.bar([i + offset for i in range(len(names))], values,
                      width=width * 0.87, color=color, label=label)
        labels = [f"{v:,.1f}" if v < 100 else f"{v:,.0f}" for v in values]
        ax.bar_label(bars, labels=labels, fontsize=8, padding=3)


def main():
    native = json.loads(NATIVE.read_text())["suite1_examples_build"]
    hosted = json.loads(HOSTED.read_text())["fixed"]
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "text.color": "#0f172a",
        "xtick.color": "#334155", "ytick.color": "#475569",
        "svg.fonttype": "none", "svg.hashsalt": "goose-everyday-builds",
    })
    fig = plt.figure(figsize=(10.5, 5.85), facecolor="white")
    fig.text(0.06, 0.955, "Everyday build times", fontsize=18, weight="bold", va="top")
    fig.text(0.06, 0.884, "Native-hosted compiler   ·   -O2 output, wall time in ms   ·   Dec 7 matched comparison",
             fontsize=10.5, weight="bold")
    upper = fig.add_gridspec(1, 1, left=0.06, right=0.98, bottom=0.53, top=0.805)
    ax = fig.add_subplot(upper[0])
    plot(ax, EXAMPLES, [
        (label, color, [native[name][key]["median_wall_s"] * 1000 for name in EXAMPLES])
        for key, label, color in NATIVE_SERIES
    ])
    ax.legend(loc="lower left", bbox_to_anchor=(0, 0.99), ncols=3, frameon=False, fontsize=9, borderaxespad=0)

    fig.text(0.06, 0.437, "Wasm64-hosted compiler   ·   -O0 output, guest time in ms   ·   Dec 11",
             fontsize=10.5, weight="bold")
    lower = fig.add_gridspec(1, len(ENGINES), left=0.06, right=0.98, bottom=0.085, top=0.31, wspace=0.28)
    for column, (key, title) in enumerate(ENGINES):
        ax = fig.add_subplot(lower[column])
        ax.set_title(title, fontsize=10, loc="left", weight="bold")
        levels = hosted[key]["levels"]
        plot(ax, HOSTED_EXAMPLES, [
            (label, color, [median(levels[level][name]["candidate"]) / 1e6 for name in HOSTED_EXAMPLES])
            for level, label, color in HOSTED_BUILDS
        ])
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="center left", bbox_to_anchor=(0.06, 0.385),
               ncols=2, frameon=False, fontsize=9, borderaxespad=0)
    fig.text(0.98, 0.025, "Lower is faster. Each panel has its own scale.",
             fontsize=8, ha="right", color="#475569")

    path = BENCH / "charts/everyday_dev_loop.svg"
    fig.savefig(path, metadata={
        "Title": "Everyday build times with the native and Wasm64 Goose compilers",
        "Description": "Native-hosted wall time and Wasm64-hosted guest time from separate dated benchmarks.",
        "Source": f"{NATIVE.relative_to(BENCH)}, {HOSTED.relative_to(BENCH)}",
        "Date": None,
    })
    plt.close(fig)
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


if __name__ == "__main__":
    main()
