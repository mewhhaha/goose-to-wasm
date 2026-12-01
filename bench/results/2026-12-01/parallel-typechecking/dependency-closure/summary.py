#!/usr/bin/env python3
"""Summarize a dependency replay comparison after checking worker evidence."""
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


def ms(value):
    return round(value / 1e6, 3)


measurements = defaultdict(list)
ordinary = {}
for row in rows:
    assert row["success"], row["mode"]
    if row["mode"] == "ordinary":
        ordinary[row["round"]] = ms(row["wall_ns"])
        continue
    launch, demand, finish, ready = map(int, marker(row, "LIVE_BUILD_DIRECT_WINDOW"))
    start, end, worker_frames, worker_diagnostics = map(int, marker(row, "LIVE_BUILD_DESCENDANT"))
    _, _, ordered_frames, ordered_diagnostics = map(int, marker(row, "LIVE_BUILD_ORDERED"))
    assert ready > 0 and not (worker_diagnostics or ordered_diagnostics), row["trace"]
    charge = {
        span[0]: list(map(int, span[1:]))
        for line in row["trace"]
        if line.startswith("LIVE_CHECKPOINT_SPAN ")
        for span in [line.split()[1:]]
    }
    receipt = any(line.startswith("LIVE_CALLEE_REUSE 96917 ") for line in row["trace"])
    values = {
        "publication_relative_to_demand_ms": ms(ready - demand),
        "publication_relative_to_finish_ms": ms(ready - finish),
        "launch_to_demand_ms": ms(demand - launch),
        "worker_check_ms": ms(end - start),
        "pack_ms": ms(ready - end),
        "cold_wall_ms": ms(row["wall_ns"]),
        "worker_frames": worker_frames,
        "ordered_frames": ordered_frames,
        "receipt_applied": int(receipt),
    }
    for role, (elapsed, user, system, minor) in charge.items():
        values.update({f"{role}_user_ms": ms(user), f"{role}_kernel_ms": ms(system),
                       f"{role}_uncharged_ms": ms(elapsed - user - system),
                       f"{role}_minor_faults": minor})
    measurements[row["mode"], row["call"]].append((row["round"], values))

result = {}
for (mode, call), values_by_round in measurements.items():
    samples = [values for _, values in values_by_round]
    combined = dict(
        rounds=len(samples),
        medians={key: round(median(sample[key] for sample in samples), 3) for key in samples[0]},
        receipt_applied_rounds=sum(sample["receipt_applied"] for sample in samples),
        ready_by_demand_rounds=sum(sample["publication_relative_to_demand_ms"] <= 0 for sample in samples),
    )
    if ordinary:
        combined["paired_cold_vs_ordinary_ms"] = round(median(
            values["cold_wall_ms"] - ordinary[round_id] for round_id, values in values_by_round
        ), 3)
    if mode == "direct-replay":
        controls = dict(measurements["direct", call])
        combined["paired_changes"] = {
            key: round(median(values[key] - controls[round_id][key]
                              for round_id, values in values_by_round), 3)
            for key in samples[0] if key != "receipt_applied"
        }

    result[f"{mode}-{call}"] = combined

if ordinary:
    result["ordinary_cold_wall_ms"] = round(median(ordinary.values()), 3)
print(json.dumps(result, indent=2))
