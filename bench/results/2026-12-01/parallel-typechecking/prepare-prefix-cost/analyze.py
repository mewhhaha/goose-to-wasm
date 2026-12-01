#!/usr/bin/env python3
"""Attribute coordinator cost before the second checkpoint."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("series", nargs="+")
parser.add_argument("--second-target", type=int, default=1028544)
args = parser.parse_args()


def data(name):
    zipped = args.runs / f"{name}.json.gz"
    path = args.runs / f"{name}.json"
    return json.loads(gzip.decompress(zipped.read_bytes()) if zipped.exists() else path.read_bytes())


def delta_interval(values):
    rng = random.Random(6811)
    draws = sorted(median(rng.choices(values, k=len(values))) for _ in range(30000))
    return [draws[int(len(draws) * q)] for q in (0.025, 0.975)]


def paired(reference, install, field):
    assert reference.keys() == install.keys()
    return [(row[field] - reference[i][field]) / 1e6 for i, row in install.items()]


def read_parts(name):
    runs = defaultdict(dict)
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        for line in trace:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                _, arm, jobs, kind, cycle = words
                assert int(jobs) == 8 and kind == "wasm"
                parts = runs[arm].setdefault(int(cycle), {})
            if words[0] == "LIVE_PREFIX_PART":
                _, phase, elapsed, user, kernel, faults = words
                assert phase not in parts
                parts[phase] = [int(elapsed)/1e6, int(user)/1e6, int(kernel)/1e6, int(faults)]
            elif words[:2] == ["LIVE_CHECKPOINT_SPAN", "join"]:
                _, phase, elapsed, user, kernel, faults = words
                parts["prepare"] = [int(elapsed)/1e6, int(user)/1e6, int(kernel)/1e6, int(faults)]
    return runs


def summarize(name):
    raw = data(name)
    runs = defaultdict(dict)
    for row in raw["rows"]:
        assert row["success"] and row["jobs"] == 8 and row["kind"] == "wasm"
        checkpoints = [[0, 1028193, 1], [1, args.second_target, 1]] if row["arm"] != "ordinary" else []
        assert row["checkpoints"] == checkpoints
        runs[row["arm"]][row["round"]] = row

    output = {"compiler": raw["compiler"], "arms": {}}
    parts = read_parts(name)
    common = ("to_open", "open", "between")
    launch = ("metadata", "pool_shutdown", "launch_setup", "fork_prepare", "fork_open",
              "activate_parent", "launch_predecessor")
    for mode, rows in runs.items():
        phases = parts[mode]
        assert phases.keys() == rows.keys()
        if any("to_open" in phase for phase in phases.values()):
            for phase in phases.values():
                assert all(key in phase for key in common)
                if mode != "ordinary":
                    assert all(key in phase for key in launch)
                    phase["to_open"] = [sum(col) for col in zip(phase["to_open"],
                        *(phase[key] for key in launch))]
                phase["prefix"] = [sum(col) for col in zip(*(phase[key] for key in common))]
        keys = sorted(set.intersection(*(set(phase) for phase in phases.values())))
        part_summary = {
            key: [median(col) for col in zip(*(phase[key] for phase in phases.values()))]
            for key in keys
        }
        part_delta = {}
        if mode != "ordinary":
            ordered = parts["ordinary"]
            for key in keys:
                if all(key in phase for phase in ordered.values()):
                    part_delta[key] = [median(col) for col in zip(*(
                        [a-b for a, b in zip(values[key], ordered[i][key])]
                        for i, values in phases.items()))]

        record = {"pairs": len(rows),
                  "wall_ms": median(r["wall_ns"] for r in rows.values()) / 1e6,
                  "parts": part_summary, "paired_parts_vs_ordinary": part_delta}
        if mode != "ordinary":
            names = ["ordinary"] if mode == "install" else ["ordinary", "install"]
            for reference in names:
                ds = paired(runs[reference], rows, "wall_ns")
                delta = {"wall_ms": median(ds), "wins": sum(d < 0 for d in ds),
                         "interval_ms": delta_interval(ds)}
                for field in ("pure_check_ns", "lifetime_ns"):
                    if field in next(iter(rows.values())):
                        delta[field.removesuffix("_ns")+"_ms"] = median(paired(runs[reference], rows, field))
                record["minus_"+reference] = delta
        output["arms"][mode] = record
    return output


args.output.write_text(json.dumps({name: summarize(name) for name in args.series}, indent=2) + "\n")
