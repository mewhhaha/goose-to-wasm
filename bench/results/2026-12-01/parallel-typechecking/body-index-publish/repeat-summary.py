#!/usr/bin/env python3
"""Compare plain cold runs and resample pairs within each series."""
import argparse
import gzip
import json
from pathlib import Path
import random
from statistics import median


def paired_deltas(path):
    report = json.loads(gzip.decompress(path.read_bytes()))
    assert report["plain_output"]
    pairs = {}
    for row in report["rows"]:
        assert row["success"] and row["returncode"] == 0
        pair = pairs.setdefault(row["round"], {})
        assert row["arm"] not in pair
        pair[row["arm"]] = row["wall_ns"] / 1e6
    assert all(pair.keys() == {"ordinary", "install"} for pair in pairs.values())
    return [pair["install"] - pair["ordinary"] for pair in pairs.values()]


def summarize(series):
    pairs = [value for part in series for value in part]
    rng = random.Random(31035)
    bootstrap = sorted(
        median(value for part in series for value in rng.choices(part, k=len(part)))
        for _ in range(10_000)
    )
    return {
        "paired": len(pairs),
        "wall_ms": round(median(pairs), 3),
        "wall_wins": sum(value < 0 for value in pairs),
        "wall_interval_ms": [round(bootstrap[i], 3) for i in (250, 9749)],
    }


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reports", nargs="+", type=Path)
args = parser.parse_args()
samples = {path.name.split(".")[0]: paired_deltas(path) for path in args.reports}
print(json.dumps({
    "series": {name: summarize([pairs]) for name, pairs in samples.items()},
    "combined": summarize(list(samples.values())),
}, indent=2))
