#!/usr/bin/env python3
"""Summarize paired specialization runs with the ordered check still enabled."""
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
    return next((line.split()[1:] for line in row["trace"] if line.startswith(prefix + " ")), [])


def ms(ns):
    return ns / 1e6


samples = defaultdict(dict)
for row in rows:
    assert row["success"], row["mode"]
    values = {"cold_wall_ms": ms(row["wall_ns"])}
    if row["mode"] != "ordinary":
        launch, demand, finish, ready = map(int, marker(row, "LIVE_BUILD_DIRECT_WINDOW"))
        start, end, worker_frames, diagnostics = map(int, marker(row, "LIVE_BUILD_DESCENDANT"))
        assert ready > 0 and not diagnostics, row["trace"]
        values.update(
            launch_to_demand_ms=ms(demand - launch),
            publication_relative_to_demand_ms=ms(ready - demand),
            publication_relative_to_finish_ms=ms(ready - finish),
            check_ms=ms(end - start),
            pack_ms=ms(ready - end),
            worker_frames=worker_frames,
        )
        slot = marker(row, "LIVE_KEYED_SLOT")
        if slot and int(slot[4]) >= 0:
            values["applied"] = 1
            values["effects"] = int(slot[4])
        else:
            values["applied"] = 0
        read = marker(row, "LIVE_KEYED_READ")
        if read:
            values["read_ms"] = ms(int(read[1]))
        local_index = marker(row, "LIVE_KEYED_INDEX")
        if local_index:
            values["index_ms"] = ms(int(local_index[0]))
        for line in row["trace"]:
            if line.startswith(("LIVE_CHECKPOINT_SPAN worker-body ", "LIVE_CHECKPOINT_SPAN ordered-body ")):
                _, role, _, user, kernel, faults = line.split()
                values.update({f"{role}_user_ms": ms(int(user)), f"{role}_kernel_ms": ms(int(kernel)),
                               f"{role}_minor_faults": int(faults)})
    samples[row["mode"]][row["round"]] = values

result = {}
for mode, by_round in samples.items():
    measurements = defaultdict(list)
    for values in by_round.values():
        for key, value in values.items():
            measurements[key].append(value)
    report = {
        "medians": {key: round(median(values), 3) for key, values in measurements.items()},
        "rounds": len(by_round),
        "applied": sum(measurements["applied"]),
        "ready_by_demand": sum(value <= 0 for value in measurements["publication_relative_to_demand_ms"]),
        "ready_by_ordered_finish": sum(value <= 0 for value in measurements["publication_relative_to_finish_ms"]),
    }
    for reference in ("ordinary", "direct"):
        if reference == mode or reference not in samples:
            continue
        deltas = defaultdict(list)
        for round_id, values in by_round.items():
            baseline = samples[reference][round_id]
            for key in values.keys() & baseline.keys():
                deltas[key].append(values[key] - baseline[key])
        report[f"paired_vs_{reference}"] = {key: round(median(deltas[key]), 3) for key in sorted(deltas)}
        report[f"cold_wall_wins_vs_{reference}"] = sum(delta < 0 for delta in deltas["cold_wall_ms"])
    result[mode] = report
print(json.dumps(result, indent=2))
