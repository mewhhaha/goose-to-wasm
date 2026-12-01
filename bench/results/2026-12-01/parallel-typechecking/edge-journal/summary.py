#!/usr/bin/env python3
"""Summarize fixed-cut timing and paired overhead of call-edge reconstruction."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("input", type=Path)
args = cli.parse_args()
rows = json.loads(args.input.read_text())["rows"]


def marker(row, prefix):
    return next(line.split()[1:] for line in row["trace"] if line.startswith(prefix + " "))


def median_fields(rows):
    return {key: round(median(row[key] for row in rows), 3) for key in rows[0]}


samples = defaultdict(dict)
for row in rows:
    assert row["success"]
    mode = row["mode"]
    values = {"cold_wall_ms": row["wall_ns"] / 1e6}
    if mode != "ordinary":
        launch, demand, finish, ready = map(int, marker(row, "LIVE_BUILD_DIRECT_WINDOW"))
        planned, wait, plan = map(int, marker(row, "LIVE_BUILD_ALLOC_TIME"))
        _, _, frames, diagnostics = map(int, marker(row, "LIVE_BUILD_DESCENDANT"))
        ordered_start, ordered_end, _, ordered_diagnostics = map(int, marker(row, "LIVE_BUILD_ORDERED"))
        assert ready > 0 and planned and not (diagnostics or ordered_diagnostics)
        values.update(
            launch_to_demand_ms=(demand - launch) / 1e6,
            publication_after_demand_ms=(ready - demand) / 1e6,
            plan_ms=plan / 1e6,
            wait_ms=wait / 1e6,
            ordered_check_ms=(ordered_end - ordered_start) / 1e6,
            worker_frames=frames,
        )
        if mode == "direct-edges":
            calls, removed, added, staged = map(int, marker(row, "LIVE_DIRECT_EDGE_REPLAY"))
            values.update(calls=calls, edges_removed=removed, edges_added=added, edges_staged=staged)
        if mode == "direct-roots":
            recorded, skipped, shares, relinked = map(int, marker(row, "LIVE_ROOT_ACTION_REPLAY"))
            values.update(root_actions=recorded, root_actions_skipped=skipped, root_shares=shares,
                          root_rows_relinked=relinked)
    samples[mode][row["round"]] = values

report = {}
for mode, by_round in samples.items():
    entry = dict(rounds=len(by_round), medians=median_fields(list(by_round.values())))
    for control in ("ordinary", "direct"):
        if control == mode or control not in samples:
            continue
        paired = []
        for number, row in by_round.items():
            reference = samples[control][number]
            paired.append({key: value - reference[key] for key, value in row.items() if key in reference})
        entry[f"paired_vs_{control}"] = median_fields(paired)
    report[mode] = entry
print(json.dumps(report, indent=2))
