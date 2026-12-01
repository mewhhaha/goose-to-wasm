#!/usr/bin/env python3
"""Summarize the audited launch timing with the ordered check still enabled."""
import argparse
import json
from pathlib import Path
from statistics import median

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("input", type=Path)
args = cli.parse_args()
rows = json.loads(args.input.read_text())["rows"]


def marker(row, prefix):
    return next(line.split()[1:] for line in row["trace"] if line.startswith(prefix + " "))


def ms(ns):
    return ns / 1e6


ordinary = {row["round"]: row["wall_ns"] for row in rows if row["mode"] == "ordinary"}
measurements = []
for row in rows:
    assert row["success"]
    if row["mode"] == "ordinary":
        continue
    start, demand, finish, ready = map(int, marker(row, "LIVE_BUILD_DIRECT_WINDOW"))
    planned, wait, plan = map(int, marker(row, "LIVE_BUILD_ALLOC_TIME"))
    _, _, frames, diagnostics = map(int, marker(row, "LIVE_BUILD_DESCENDANT"))
    p_start, p_end, _, p_diagnostics = map(int, marker(row, "LIVE_BUILD_ORDERED"))
    assert ready > 0 and planned and not (diagnostics or p_diagnostics), row["trace"]
    measurements.append(dict(
        launch_to_demand_ms=ms(demand - start),
        publication_after_demand_ms=ms(ready - demand),
        wait_ms=ms(wait),
        plan_ms=ms(plan),
        ordered_body_ms=ms(p_end - p_start),
        worker_frames=frames,
        cold_wall_ms=ms(row["wall_ns"]),
        paired_wall_change_ms=ms(row["wall_ns"] - ordinary[row["round"]]),
    ))
result = dict(rounds=len(measurements), ordinary_median_ms=round(ms(median(ordinary.values())), 3),
              medians={key: round(median(row[key] for row in measurements), 3) for key in measurements[0]})
print(json.dumps(result, indent=2))
