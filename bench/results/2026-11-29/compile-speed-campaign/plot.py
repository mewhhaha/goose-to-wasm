"""Plot matched Blot2 rebuilds using the timings and order in the paired runs."""
import json
from pathlib import Path
from statistics import median

import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
one = json.loads((here / "batchA-one-shot.json").read_text())["results"]
watch = json.loads((here / "batchA-watch.json").read_text())["rows"]
plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "blot-isl-chunks"})
fig, ax = plt.subplots(figsize=(8, 3), layout="constrained")
labels = ["Scalar", "Scalar (watch)", "Structural", "Structural (watch)"]
for variant, label, color in [(0, "Snapshot 79 sources", "#64748b"), (1, "Revised lifetime cache", "#0f766e")]:
    values = []
    for edit in ("scalar", "structural"):
        values.append(median(r["ms"] for r in one[edit][str(variant)]))
        values.append(median(r["ms"] for r in watch if r["variant"] == variant and r["edit"] == edit))
    bars = ax.barh([i + (variant - .5) * .36 for i in range(4)], values, .33, label=label, color=color)
    ax.bar_label(bars, fmt="%.0f", padding=3)
ax.set_yticks(range(4), labels)
ax.invert_yaxis()
ax.set_xlim(0, 750)
ax.set_xlabel("Median wall time (ms), five paired revisions per edit")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=2, frameon=False)
fig.savefig(here / "structural.svg", metadata={"Date": None})
path = here / "structural.svg"
path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
