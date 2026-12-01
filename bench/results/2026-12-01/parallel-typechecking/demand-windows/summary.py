#!/usr/bin/env python3
"""Summarize surveyed deadlines and matched Blot2 publication trials."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def load(path):
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    return json.loads(data)


def measurements(row):
    trace = {line.split()[0]: line.split()[1:] for line in row["trace"]}
    result = {"cold_ms": row["wall_ns"] / 1e6}
    for key in ("parse", "pure_check", "lifetime", "backend"):
        if f"{key}_ns" in row:
            result[f"{key}_ms"] = row[f"{key}_ns"] / 1e6
    if "LIVE_BUILD_DIRECT_WINDOW" in trace:
        launch, demand, _, ready = map(int, trace["LIVE_BUILD_DIRECT_WINDOW"])
        result["launch_to_demand_ms"] = (demand - launch) / 1e6
        if ready:
            result["ready_after_demand_ms"] = (ready - demand) / 1e6
    if "LIVE_BUILD_DESCENDANT" in trace:
        begin, end, frames, diagnostics = map(int, trace["LIVE_BUILD_DESCENDANT"])
        result["worker_frames"] = frames
        result["worker_diagnostics"] = diagnostics
        result["worker_body_ms"] = (end - begin) / 1e6
        if "ready_after_demand_ms" in result:
            result["pack_ms"] = (ready - end) / 1e6
    if "LIVE_BUILD_ORDERED" in trace:
        begin, end, frames, _ = map(int, trace["LIVE_BUILD_ORDERED"])
        result["ordered_body_ms"] = (end - begin) / 1e6
        result["ordered_frames"] = frames
    if "LIVE_BUILD_BODY_PACKET" in trace:
        result["packet_mib"] = int(trace["LIVE_BUILD_BODY_PACKET"][1]) / 1024**2
    if "LIVE_BUILD_ALLOC_TIME" in trace:
        _, wait, plan = map(int, trace["LIVE_BUILD_ALLOC_TIME"])
        result["join_wait_ms"] = wait / 1e6
        result["plan_ms"] = plan / 1e6
    if "LIVE_DIRECT_PREPARE" in trace:
        rows, indexes = map(int, trace["LIVE_DIRECT_PREPARE"])
        result["stage_rows_ms"] = rows / 1e6
        result["stage_indexes_ms"] = indexes / 1e6
    if "LIVE_ISOLATED_COPY" in trace:
        result["launch_copy_ms"] = int(trace["LIVE_ISOLATED_COPY"][2]) / 1e6
    if "LIVE_DIRECT_INSTALLED" in trace:
        _, elapsed = map(int, trace["LIVE_DIRECT_INSTALLED"])
        result["publish_ms"] = elapsed / 1e6
    return result


def summarize(report):
    rounds = defaultdict(dict)
    for row in report["rows"]:
        assert row["success"] and row["returncode"] == 0
        value = measurements(row)
        name = row["mode"]
        if name != "ordinary":
            assert value["publish_ms"] > 0 and value["ordered_body_ms"] == 0
        assert name not in rounds[row["round"]]
        rounds[row["round"]][name] = value
    trials = list(rounds.values())
    assert trials and all(t.keys() == trials[0].keys() for t in trials)
    stats = {}
    for mode, fields in trials[0].items():
        stats[mode] = {k: round(median(t[mode][k] for t in trials), 3) for k in fields}
        if mode == "ordinary":
            continue
        refs = ["ordinary"] if "ordinary" in trials[0] else []
        if mode == "direct-compact" and "direct-segments" in trials[0]:
            refs.append("direct-segments")
        if mode == "direct-parallel" and "direct-compact" in trials[0]:
            refs.append("direct-compact")
        if mode == "direct-isolated" and "direct-parallel" in trials[0]:
            refs.append("direct-parallel")
        if mode == "direct-patchwise" and "direct-parallel" in trials[0]:
            refs.append("direct-parallel")
        pair_fields = ("cold_ms", "pure_check_ms", "lifetime_ms",
                       "launch_to_demand_ms", "ready_after_demand_ms",
                       "join_wait_ms", "pack_ms", "stage_rows_ms", "stage_indexes_ms")
        if mode == "direct-patchwise":
            pair_fields += ("plan_ms", "publish_ms")
        for ref in refs:
            for field in pair_fields:
                if field in stats[mode] and field in trials[0][ref]:
                    pairs = [t[mode][field] - t[ref][field] for t in trials]
                    stats[mode][f"paired_{field}_vs_{ref}"] = round(median(pairs), 3)
                    if field == "cold_ms":
                        stats[mode][f"cold_wins_vs_{ref}"] = sum(delta < 0 for delta in pairs)
    return {"compiler": report["compiler"], "rounds": len(trials), "medians": stats}


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reports", nargs="+", type=Path)
parser.add_argument("--survey", action="store_true")
args = parser.parse_args()
out = {}
for path in args.reports:
    report = load(path)
    name = path.name.split(".")[0]
    if args.survey:
        out[name] = [
            {"launch": row["call"], "ordinary_output_matches": row["success"],
             **{k: round(v, 3) for k, v in measurements(row).items()}}
            for row in report["rows"]
        ]
    else:
        out[name] = summarize(report)
print(json.dumps(out, indent=2))
