#!/usr/bin/env python3
"""Measure bytes carried by private index allocations and publication time."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median


def summarize(path):
    report = json.loads(gzip.decompress(path.read_bytes()))
    by_arm = defaultdict(lambda: defaultdict(list))
    for row in report["rows"]:
        assert row["success"] and row["returncode"] == 0
        if row["round"] < 0 or row["arm"] == "ordinary":
            continue
        assert len(row["packets"]) == len(row["shared"]) == 2
        fields = by_arm[row["arm"]]
        for stage, (packet, shared) in enumerate(zip(row["packets"], row["shared"], strict=True)):
            fields[f"packet_{stage}_inline_bytes"].append(packet[0])
            fields[f"packet_{stage}_shared_bytes"].append(shared[0])
            fields[f"packet_{stage}_total_bytes"].append(packet[0] + shared[0])
    name = path.name.split(".")[0]
    trace = path.with_name(name + ".log.gz")
    with gzip.open(trace, "rt") as lines:
        arm = None
        before = after = rows = stored = 0

        def finish():
            if arm is not None and rows:
                by_arm[arm]["indexed_rows_dense"].append(rows)
                by_arm[arm]["indexed_rows_sent"].append(stored)
                by_arm[arm]["indexed_tail_before_bytes"].append(before)
                by_arm[arm]["indexed_tail_after_bytes"].append(after)

        for line in lines:
            fields = line.split()
            if not fields:
                continue
            tag = fields[0]
            if tag == "RUN":
                finish()
                arm = fields[1] if int(fields[-1]) >= 0 else None
                before = after = rows = stored = 0
            elif arm and tag == "LIVE_BODY_INDEX_TAIL":
                _, count, present, dense, packed = map(int, fields[1:])
                rows += count
                stored += present
                before += dense
                after += packed
            elif arm and tag == "LIVE_STATE_PROJECT":
                by_arm[arm]["project_tables_ms"].append(int(fields[1]) / 1e6)
                by_arm[arm]["finish_indexes_ms"].append(int(fields[2]) / 1e6)
            elif arm and tag == "LIVE_CHECKPOINT_SPAN" and fields[1] in ("first-join", "join"):
                by_arm[arm][fields[1] + "_ms"].append(int(fields[2]) / 1e6)
        finish()
    return {arm: {field: round(median(values), 3) for field, values in fields.items()}
            for arm, fields in by_arm.items()}


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reports", nargs="+", type=Path)
args = parser.parse_args()
print(json.dumps({path.name.split(".")[0]: summarize(path) for path in args.reports}, indent=2))
