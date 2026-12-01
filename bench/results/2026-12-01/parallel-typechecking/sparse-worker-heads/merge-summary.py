#!/usr/bin/env python3
"""Attribute the two ordered joins using the kernel and per-stage traces."""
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
runs = sum(row["arm"] == "install" for row in report["rows"])
for row in report["rows"]:
    assert row["success"] and row["returncode"] == 0
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"]
    if row["arm"] == "install":
        assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]

parts = ({}, {})
rows = ({}, {})
by_join = ({}, {})
times = (defaultdict(list), defaultdict(list))
row_times = (defaultdict(list), defaultdict(list))
spans = (defaultdict(list), defaultdict(list))


def finish():
    for index in range(2):
        for field, where in zip(
            (parts, rows, by_join), (times, row_times, spans), strict=True
        ):
            for key, value in field[index].items():
                where[index][key].append(value)
            field[index].clear()


with gzip.open(args.trace, "rt") as file:
    for line in file:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "RUN":
            finish()
        elif fields[0] == "LIVE_MERGE_PART":
            stage, name, table, time = fields[1:]
            index = int(stage)
            if name == "rows":
                totals = rows[index]
                assert table not in totals
                totals[table] = int(time) / 1e6
            totals = parts[index]
            totals[name] = totals.get(name, 0) + int(time) / 1e6
        elif fields[:2] in (["LIVE_CHECKPOINT_SPAN", "first-join"],
                            ["LIVE_CHECKPOINT_SPAN", "join"]):
            index = int(fields[1] == "join")
            span = by_join[index]
            for key, value in zip(("wall_ms", "user_ms", "system_ms", "minor_faults"),
                                  map(int, fields[2:]), strict=True):
                span[key] = value if key == "minor_faults" else value / 1e6
finish()


def medians(group):
    assert group
    assert all(len(values) == runs for values in group.values()), group
    return {key: round(median(values), 3) for key, values in
            sorted(group.items(), key=lambda item: -median(item[1]))}


print(json.dumps({
    "rounds": runs,
    "joins": {
        name: {
            "span": medians(spans[index]),
            "parts_ms": medians(times[index]),
            "serial_tables_ms": medians(row_times[index]),
        }
        for index, name in enumerate(("initOpen", "complete"))
    },
}, indent=2))
