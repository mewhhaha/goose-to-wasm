from pathlib import Path
import json
from statistics import median

import matplotlib.pyplot as plt

directory = Path(__file__).resolve().parent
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
fig.savefig(directory / "warnings.svg", metadata={"Date": None})
chart = directory / "warnings.svg"
chart.write_text("\n".join(line.rstrip() for line in chart.read_text().splitlines()) + "\n")
