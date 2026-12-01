#!/usr/bin/env python3
"""Summarize paired times and both worker packets in each Blot2 run."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import median

PACKET_FIELDS = (
    "bytes", "saved_pages", "software_faults", "changed_rows", "launch_ms",
    "setup_ms", "check_ms", "pack_ms", "ready_after_demand_ms",
)
TIME_FIELDS = ("wall_ns", "pure_check_ns", "lifetime_ns")


def median_interval(values):
    rng = random.Random(31035)
    medians = sorted(median(rng.choices(values, k=len(values))) for _ in range(10_000))
    return [round(medians[index], 3) for index in (250, 9749)]


def summarize(path):
    data = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    report = json.loads(data)
    expected = report["expected"]
    arms = defaultdict(dict)
    for row in report["rows"]:
        assert row["success"] and row["returncode"] == 0
        assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"]
        if row["round"] < 0:
            continue
        arm = row["arm"]
        assert row["round"] not in arms[arm]
        if arm != "ordinary":
            assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
            assert len(row["packets"]) == 2
        arms[arm][row["round"]] = row

    ordinary = arms["ordinary"]
    result = {}
    for arm, runs in arms.items():
        assert runs.keys() == ordinary.keys()
        sample = next(iter(runs.values()))
        fields = [field for field in TIME_FIELDS if field in sample]
        row = {field.removesuffix("_ns") + "_ms":
               round(median(run[field] for run in runs.values()) / 1e6, 3) for field in fields}
        row["cpu_pressure_pct"] = round(median(
            run["cpu_pressure_us"] * 1e5 / run["wall_ns"] for run in runs.values()), 3)
        if arm != "ordinary":
            row["packets"] = []
            for index in range(2):
                packet = {}
                for col, field in enumerate(PACKET_FIELDS):
                    val = median(run["packets"][index][col] for run in runs.values())
                    packet[field] = round(val / 1e6, 3) if field.endswith("_ms") else val
                row["packets"].append(packet)
            refs = ["ordinary"]
            if arm != "install":
                refs.append("install")
            row["paired"] = {}
            for ref in refs:
                changes = {}
                row["paired"][ref] = changes
                for field in fields:
                    pairs = [(run[field] - arms[ref][i][field]) / 1e6 for i, run in runs.items()]
                    changes[field.removesuffix("_ns") + "_ms"] = round(median(pairs), 3)
                    if field == "wall_ns":
                        changes["wall_wins"] = sum(delta < 0 for delta in pairs)
                        changes["wall_interval_ms"] = median_interval(pairs)
        result[arm] = row
    return {"compiler": report["compiler"], "rounds": len(ordinary), "arms": result}


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reports", nargs="+", type=Path)
args = parser.parse_args()
print(json.dumps({path.name.split(".")[0]: summarize(path) for path in args.reports}, indent=2))
