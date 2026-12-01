#!/usr/bin/env python3
"""Measure the wait for each tape and packet, and the complete ordered join."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", type=Path)
parser.add_argument("trace", type=Path)
args = parser.parse_args()
data = args.report.read_bytes()
report = json.loads(gzip.decompress(data) if args.report.suffix == ".gz" else data)
expected = report["expected"]
timings = defaultdict(dict)
for row in report["rows"]:
    assert row["success"] and row["returncode"] == 0
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"]
    if row["arm"] == "ordinary":
        continue
    assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
    runs = timings[row["arm"]]
    assert row["round"] not in runs
    runs[row["round"]] = [
        {"packet_relative_ms": packet[8] / 1e6, "pack_ms": packet[7] / 1e6}
        for packet in row["packets"]
    ]
    assert len(runs[row["round"]]) == 2

arm, index = None, None
tape_stage = 0
with gzip.open(args.trace, "rt") as file:
    for line in file:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "RUN":
            if arm in timings:
                assert tape_stage == 2
            arm, index = fields[1], int(fields[-1])
            tape_stage = 0
        elif arm in timings and fields[0] == "NATIVE_OWNERSHIP":
            assert tape_stage < 2
            row = timings[arm][index][tape_stage]
            row["tape_relative_ms"] = int(fields[9]) / 1e6
            row["map_ms"] = (int(fields[7]) + int(fields[8])) / 1e6
            tape_stage += 1
        elif arm in timings and fields[:2] in (
            ["LIVE_CHECKPOINT_SPAN", "first-join"], ["LIVE_CHECKPOINT_SPAN", "join"],
        ):
            stage = int(fields[1] == "join")
            timings[arm][index][stage]["join_ms"] = int(fields[2]) / 1e6
assert tape_stage == 2


def summarize(arms):
    result = {}
    for arm, runs in arms.items():
        result[arm] = {}
        for stage, name in enumerate(("initOpen", "complete")):
            fields = runs[next(iter(runs))][stage]
            assert set(fields) == {"packet_relative_ms", "pack_ms", "tape_relative_ms", "map_ms", "join_ms"}
            result[arm][name] = {
                field: round(median(row[stage][field] for row in runs.values()), 3)
                for field in fields
            }
    return result


assert set(timings) == {"install", "install-early-ownership"}
base = timings["install"]
change = timings["install-early-ownership"]
assert base.keys() == change.keys()
deltas = {"paired": {
    i: [{field: stage[field] - base[i][s][field] for field in stage}
        for s, stage in enumerate(change[i])]
    for i in base
}}
print(json.dumps({"rounds": len(base), "arms": summarize(timings), **summarize(deltas)}, indent=2))
