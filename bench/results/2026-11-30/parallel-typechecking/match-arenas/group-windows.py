"""Group measured body and argument work between potential coordinator barriers."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path


def group(trace, ordered_calls):
    open_windows = defaultdict(int)
    windows = []
    barriers = 0
    for owner, _, phase, ns, _, types, _, _, effects, specializations in trace:
        if types or effects or specializations or ordered_calls and phase in (2, 3):
            barriers += 1
            if owner in open_windows:
                windows.append(open_windows.pop(owner))
        elif phase in (0, 1):
            open_windows[owner] += ns
    windows.extend(open_windows.values())
    thresholds = {}
    for us in (1, 5, 10, 25, 50, 100):
        qualifying = [ns for ns in windows if ns >= us * 1000]
        thresholds[us] = {"windows": len(qualifying), "work_ns": sum(qualifying)}
    return {
        "barrier_intervals": barriers,
        "windows": len(windows),
        "work_ns": sum(windows),
        "thresholds_us": thresholds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with gzip.open(args.trace, "rt") as stream:
        trace = [tuple(map(int, line.split())) for line in stream]
    result = {
        "ordered_calls": group(trace, True),
        "only_tracked_shared_growth": group(trace, False),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
