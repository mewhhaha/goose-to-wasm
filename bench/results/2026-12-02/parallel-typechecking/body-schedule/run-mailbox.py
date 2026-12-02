#!/usr/bin/env python3
"""Time a persistent request/reply channel with two integers per request."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    start = os.getloadavg()
    arms = [(a, b, batch) for a, b in ((0, 1), (0, 8)) for batch in (1, 4, 16, 64)]
    rows = []
    for r in range(7):
        offset = r % len(arms)
        order = arms[offset:] + arms[:offset]
        for arm in reversed(order) if r % 2 else order:
            row = json.loads(subprocess.check_output([args.executable.resolve(), *map(str, arm)]))
            row["round"] = r + 1
            rows.append(row)
    summary = {}
    for a, b, batch in arms:
        ns = [row["elapsed_ns"] / row["rounds"] for row in rows
              if row["cpus"] == [a, b] and row["batch"] == batch]
        median = statistics.median(ns)
        summary[f"{a}-{b} batch{batch}"] = {"roundtrip_ns": median, "per_request_ns": median / batch}
    report = dict(executable_sha256=hashlib.sha256(args.executable.read_bytes()).hexdigest(),
                  load_start=start, load_end=os.getloadavg(), summary=summary, rows=rows)
    args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
