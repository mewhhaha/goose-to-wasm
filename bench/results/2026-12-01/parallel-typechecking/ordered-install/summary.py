#!/usr/bin/env python3
"""Summarize paired direct-publication trials."""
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


def signals(trace):
    for line in trace:
        pieces = line.split()
        name = pieces[0]
        if name == "LIVE_BUILD_DIRECT_WINDOW":
            launch, demand, _, ready = map(int, pieces[1:])
            yield "launch_to_demand_ms", (demand - launch) / 1e6
            yield "ready_after_demand_ms", (ready - demand) / 1e6
        elif name == "LIVE_BUILD_ALLOC_TIME":
            yield "allocation_plan_ms", int(pieces[3]) / 1e6
        elif name == "LIVE_DIRECT_PREPARE":
            yield "stage_rows_ms", int(pieces[1]) / 1e6
            yield "rebuild_indexes_ms", int(pieces[2]) / 1e6
        elif name == "LIVE_DIRECT_INSTALLED":
            yield "publication_ms", int(pieces[2]) / 1e6
        elif name == "LIVE_DIRECT_SPARSE_BYTES":
            yield "published_mib", int(pieces[1]) / 1024**2
        elif name == "LIVE_BUILD_ORDERED":
            yield "ordered_body_ms", (int(pieces[2]) - int(pieces[1])) / 1e6
            yield "checking_frames", int(pieces[3])


def summarize(report):
    rounds = defaultdict(dict)
    for row in report["rows"]:
        assert row["success"] and row["returncode"] == 0
        mode = row["mode"]
        assert mode not in rounds[row["round"]]
        values = dict(signals(row["trace"]))
        values["cold_ms"] = row["wall_ns"] / 1e6
        if mode in ("direct-install", "direct-sparse", "direct-segments"):
            assert values["ordered_body_ms"] == 0 and values["publication_ms"] > 0
        rounds[row["round"]][mode] = values
    trials = list(rounds.values())
    assert trials and all(t.keys() == trials[0].keys() for t in trials)
    stats = {}
    for mode, fields in trials[0].items():
        stats[mode] = {k: round(median(t[mode][k] for t in trials), 3) for k in fields}
        stats[mode]["paired_cold_vs_ordinary_ms"] = round(
            median(t[mode]["cold_ms"] - t["ordinary"]["cold_ms"] for t in trials), 3
        )
    for mode, reference in (("direct-install", "direct"), ("direct-sparse", "direct-install"), ("direct-segments", "direct-sparse")):
        if mode not in stats or reference not in stats:
            continue
        stats[mode][f"paired_cold_vs_{reference}_ms"] = round(
            median(t[mode]["cold_ms"] - t[reference]["cold_ms"] for t in trials), 3
        )
        if "publication_ms" in stats[reference]:
            stats[mode][f"paired_publication_vs_{reference}_ms"] = round(
                median(t[mode]["publication_ms"] - t[reference]["publication_ms"] for t in trials), 3
            )
    return {"compiler": report["compiler"], "rounds": len(trials), "medians": stats}


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", type=Path)
args = parser.parse_args()
print(json.dumps(summarize(load(args.report)), indent=2))
