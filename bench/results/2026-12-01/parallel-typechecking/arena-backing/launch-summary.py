#!/usr/bin/env python3
"""Read launch, packet wait, and publication measurements from paired traces."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

TIMES = {
    "LIVE_DUAL_SNAPSHOT": "launch_setup_ms",
    "LIVE_ARENA_PRIVATE": "freeze_ms",
    "LIVE_ARENA_BORROW": "borrow_ms",
    "LIVE_ARENA_REHOME": "anonymous_copy_ms",
}


def summarize(path):
    result = defaultdict(lambda: defaultdict(list))
    with gzip.open(path, "rt") as trace:
        for line in trace:
            fields = line.split()
            if not fields:
                continue
            tag = fields[0]
            if tag == "RUN":
                arm, timing = fields[1], int(fields[-1]) >= 0
            elif timing and tag in TIMES:
                result[arm][TIMES[tag]].append(int(fields[-1]) / 1e6)
            elif timing and tag == "LIVE_CHECKPOINT_SPAN":
                result[arm][fields[1] + "_ms"].append(int(fields[2]) / 1e6)
                result[arm][fields[1] + "_minor_faults"].append(int(fields[-1]))
            elif timing and tag == "LIVE_HYBRID_COPIED":
                result[arm]["copied_pages"].append(int(fields[1]))
    return {arm: {field: round(median(values), 3) for field, values in fields.items()}
            for arm, fields in result.items()}


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("traces", nargs="+", type=Path)
args = parser.parse_args()
print(json.dumps({trace.name.split(".")[0]: summarize(trace) for trace in args.traces}, indent=2))
