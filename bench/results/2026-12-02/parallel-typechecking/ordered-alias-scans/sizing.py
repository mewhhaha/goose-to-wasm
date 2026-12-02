#!/usr/bin/env python3
"""Measure serial body windows outside the installed worker results."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median


def measure(path):
    launch, later_launch = None, None
    samples = {}
    entries = {}
    with gzip.open(path, "rt") as source:
        for line in source:
            stamp, tag, node, token, site, _ = map(int, line.split())
            if tag == 101 and site == 9603:
                assert launch is None
                launch = stamp
            if tag == 101 and site == 635492:
                assert later_launch is None
                later_launch = stamp
            if node not in targets:
                continue
            if tag == 1:
                assert node not in entries
                entries[node] = (stamp, token)
            if tag == 2:
                start, name_token = entries.pop(node)
                assert node not in samples and launch is not None
                samples[node] = {
                    "source_token": name_token,
                    "elapsed_ms": (stamp - start) / 1e6,
                    "starts_after_first_launch_ms": (start - launch) / 1e6,
                }
    assert not entries and samples.keys() == targets.keys() and later_launch is not None
    for node, row in samples.items():
        row["name"] = targets[node]
        row["starts_after_later_launch_ms"] = row["starts_after_first_launch_ms"] - (later_launch - launch) / 1e6
    return samples


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("traces", type=Path, nargs="+")
args = parser.parse_args()
targets = {226773: "validateMemberRequirements", 546931: "lowerWithOrigins",
           1620360: "dependency_cli.process"}
rows = [measure(path) for path in args.traces]
summary = {
    name: {key: round(median(row[node][key] for row in rows), 3)
           for key in ("elapsed_ms", "starts_after_first_launch_ms", "starts_after_later_launch_ms")}
    for node, name in targets.items()
}
print(json.dumps({"samples": rows, "medians": summary}, indent=2, sort_keys=True))
