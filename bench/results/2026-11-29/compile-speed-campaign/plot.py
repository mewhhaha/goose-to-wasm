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

host = json.loads((here / "host-session.json").read_text())["rows"]
fig, ax = plt.subplots(figsize=(7.5, 2.5), layout="constrained")
for i, mode in enumerate(["fresh", "resident"]):
    values = [median(r["ms"] for r in host if r["mode"] == mode and r["edit"] == edit)
              for edit in ["scalar", "structural"]]
    bars = ax.barh([j + (i - .5) * .36 for j in range(2)], values, .33,
                   label=mode.capitalize(), color=["#64748b", "#0f766e"][i])
    ax.bar_label(bars, fmt="%.0f", padding=3)
ax.set_yticks(range(2), ["Scalar", "Structural"])
ax.invert_yaxis()
ax.set_xlim(0, max(r["ms"] for r in host if r["edit"] != "prime") * 1.1)
ax.set_xlabel("Host wall time to build Fibonacci with edited Blot2 (ms)")
ax.spines[["top", "right", "left"]].set_visible(False)
ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=2, frameon=False)
path = here / "host-session.svg"
fig.savefig(path, metadata={"Date": None})
path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")

# Each comparison has its own baseline under the load recorded in the report.
wake = json.loads((here / "watch-events.json").read_text())["rows"]
types = json.loads((here / "type-propagation.json").read_text())
phase = types["simple-phase-final"]["rows"]
paired = types["simple-paired"]["results"]
fig, axes = plt.subplots(1, 2, figsize=(9, 2.7), layout="constrained")
for i, label, color in [(0, "Before", "#64748b"), (1, "After", "#0f766e")]:
    short = [median(r["first_read_ms"] for r in wake if r["variant"] == i),
             median(r["type_prepare_ns"] / 1e6 for r in phase if r["variant"] == i)]
    full = [median(r["ms"] for r in wake if r["variant"] == i),
            median(r["ms"] for r in paired["scalar"][str(i)]),
            median(r["ms"] for r in paired["structural"][str(i)])]
    for ax, values in zip(axes, (short, full)):
        bars = ax.barh([j + (i - .5) * .35 for j in range(len(values))], values, .32, color=color, label=label)
        ax.bar_label(bars, fmt="%.0f", padding=3)
for ax, labels, limit in zip(axes, (["Save to source read", "Type preparation"],
                                    ["Save to Wasm", "Scalar rebuild", "Structural rebuild"]), [80, 900]):
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlim(0, limit)
    ax.invert_yaxis()
    ax.set_xlabel("Median time (ms)")
    ax.spines[["top", "right", "left"]].set_visible(False)
axes[0].legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False)
path = here / "watch-types.svg"
fig.savefig(path, metadata={"Date": None})
path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
