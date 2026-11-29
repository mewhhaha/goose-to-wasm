from pathlib import Path
import json
from statistics import median

import matplotlib.pyplot as plt
import numpy as np

directory = Path(__file__).resolve().parent


def save_svg(fig, path: Path) -> None:
    fig.savefig(path, metadata={"Date": None})
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
    plt.close(fig)


# 1. Warning-replay paired chart (unchanged Blot2 under load)
rows = json.loads((directory / "warnings.json").read_text())["results"]["unchanged"]
values = [median(row["ms"] for row in rows[key]) for key in ("0", "1")]
plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "goose-warning-cache"})
fig, ax = plt.subplots(figsize=(7.7, 2.5), layout="constrained")
bars = ax.barh(["Previous compiler", "With warning replay"], values, color=["#64748b", "#0f766e"])
ax.invert_yaxis()
ax.bar_label(bars, labels=[f"{value:,.0f} ms" for value in values], padding=6)
ax.set_xlim(0, max(values) * 1.19)
ax.set_title("Unchanged Blot2 rebuild with four warnings", loc="left")
ax.set_xlabel("Median wall time across five paired runs (ms)")
ax.spines[["top", "right", "left"]].set_visible(False)
save_svg(fig, directory / "warnings.svg")

# 2. Batch 2 paired one-shot (SHA-NI) + separate resident --watch chart
paired = json.loads((directory / "paired-final.json").read_text())["results"]
watch_rows = json.loads((directory / "watch-final.json").read_text())["rows"]

categories = [
    "Unchanged\n(--cache-dir, 4 warnings)",
    "Scalar edit\n(.life certificate hit)",
    "Structural edit\n(.isl 737/957 islands)",
]
base_vals = [
    median(r["ms"] for r in paired["unchanged"]["0"]),
    median(r["ms"] for r in paired["scalar"]["0"]),
    median(r["ms"] for r in paired["structural"]["0"]),
]
cand_vals = [
    median(r["ms"] for r in paired["unchanged"]["1"]),
    median(r["ms"] for r in paired["scalar"]["1"]),
    median(r["ms"] for r in paired["structural"]["1"]),
]
watch_vals = [
    None,
    median(r["ms"] for r in watch_rows if r["edit"] == "scalar"),
    median(r["ms"] for r in watch_rows if r["edit"] == "structural"),
]

plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "goose-blot2-rebuilds-b2"})
fig, ax = plt.subplots(figsize=(8.2, 4.1), layout="constrained")
y = np.arange(len(categories), dtype=float)
h = 0.25

b0 = ax.barh(y - h, base_vals, height=h, color="#64748b", label="1b056c7 one-shot (paired)")
b1 = ax.barh(y, cand_vals, height=h, color="#0f766e", label="HEAD one-shot + SHA-NI (paired)")
w_y = [yi + h for yi, v in zip(y, watch_vals) if v is not None]
w_v = [v for v in watch_vals if v is not None]
b2 = ax.barh(w_y, w_v, height=h, color="#0284c7", label="HEAD --watch (separate run, 171/172 modules reused)")

ax.set_yticks(y)
ax.set_yticklabels(categories)
ax.invert_yaxis()

ax.bar_label(b0, labels=[f"{v:.1f} ms" for v in base_vals], padding=5, fontsize=9)
cand_labels = [
    f"{c:.1f} ms ({(c / b - 1) * 100:+.1f}%)" for b, c in zip(base_vals, cand_vals)
]
ax.bar_label(b1, labels=cand_labels, padding=5, fontsize=9, color="#0f766e", fontweight="bold")
watch_labels = [
    f"{w:.1f} ms ({(w / c - 1) * 100:+.1f}% vs one-shot)"
    for c, w in zip(cand_vals[1:], w_v)
]
ax.bar_label(b2, labels=watch_labels, padding=5, fontsize=9, color="#0369a1", fontweight="bold")

ax.set_xlim(0, max(base_vals) * 1.44)
ax.set_title("Blot2 (79.0k LOC, Wasm64 -O0, --jobs 8): SHA-NI cache & --watch rebuilds", loc="left", fontsize=11, fontweight="bold")
ax.set_xlabel("Median wall time across five runs (ms, matched unprofiled Clang 23 -O2)")
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="x", linestyle=":", alpha=0.45)
ax.set_axisbelow(True)
ax.legend(loc="upper right", frameon=True, framealpha=0.95, fontsize=8.5)
save_svg(fig, directory / "rebuilds.svg")
