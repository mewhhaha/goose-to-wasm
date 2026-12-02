#!/usr/bin/env python3
"""Summarize paired lower-batch runs and the work installed in each."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


HERE = Path(__file__).resolve().parent
PAIRED_STATS = runpy.run_path(
    str(HERE / "../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py")
)["paired_stats"]


def load(path):
    rows = json.loads(path.read_bytes())["rows"]
    groups = defaultdict(dict)
    for row in rows:
        groups[row["mode"]][row["round"]] = row
    ordinary = groups.get("ordinary", {})
    summary = {}
    for name, grid in groups.items():
        metrics = ("ms", "parse_ms", "check_ms", "lifetime_ms", "backend_ms")
        medians = {k: median(row[k] for row in grid.values()) for k in metrics if k in next(iter(grid.values()))}
        paired = {k: PAIRED_STATS([row[k] - ordinary[i][k] for i, row in grid.items()])
                  for k in medians} if ordinary.keys() == grid.keys() and name != "ordinary" else {}
        installs = Counter()
        phases = defaultdict(list)
        lower = []
        for row in grid.values():
            if "lower" in row["bodies"]["P"]:
                lower.append(row["bodies"]["P"]["lower"]["ms"])
            for item in row["transfers"]:
                if item["state"] in ("publish", "installed", "wait"):
                    phases[item["state"], item["item"]].append(item["ns"] / 1e6)
                if item["state"] == "installed":
                    installs[item["item"]] += 1
        summary[name] = dict(rounds=len(grid), medians=medians, paired=paired,
                             installs=dict(installs), ordinary_lower_median_ms=median(lower) if lower else None,
                             transfer_ms={f"{kind}.{fn}": median(values) for (kind, fn), values in sorted(phases.items())})
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("reports", type=Path, nargs="+")
    args = p.parse_args()
    args.out.write_text(json.dumps({p.stem: load(p) for p in args.reports}, indent=2) + "\n")


if __name__ == "__main__":
    main()
