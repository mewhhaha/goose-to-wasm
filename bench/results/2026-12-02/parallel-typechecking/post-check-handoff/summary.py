#!/usr/bin/env python3
"""Verify the cold handoff samples and compare phase work against ordered checking."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


SNAPSHOT = runpy.run_path(str(Path(__file__).parent / "../snapshot-copy/summary.py"))
ORDERED = {"ordinary", "ordinary-copy-control"}
COUNTERS = ("wall_ms", "thread_user_ms", "thread_system_ms", "thread_minor_faults",
            "thread_preemptions", "process_user_ms", "process_system_ms", "process_minor_faults",
            "process_preemptions")


def read(path):
    rows = defaultdict(dict)
    tagged = SNAPSHOT["VERIFY"]["tagged"]
    for expected, row, log in SNAPSHOT["VERIFY"]["traces"](path):
        arm, index = row["arm"], row["round"]
        ordered = row | {"arm": "ordinary"} if arm in ORDERED else row
        SNAPSHOT["VERIFY"]["verify"](expected, ordered, log)
        phases = defaultdict(list)
        for phase, *counters in tagged(log, "LIVE_POST_PHASE"):
            phases[phase].append(tuple(map(int, counters)))
        metrics = {}
        for phase, samples in phases.items():
            assert all(len(sample) == len(COUNTERS) for sample in samples)
            metrics[phase] = {"calls": len(samples)}
            for key, values in zip(COUNTERS, zip(*samples, strict=True), strict=True):
                metrics[phase][key] = sum(values) / 1e6 if key.endswith("_ms") else sum(values)
        rows[arm][index] = {
            "attempts": tagged(log, "LIVE_POST_ATTEMPT"),
            "phases": metrics,
            "inputs": {name: [int(length), fingerprint]
                       for name, length, fingerprint in tagged(log, "LIVE_POST_INPUT")},
            "layouts": {name: list(map(int, amounts))
                        for name, *amounts in tagged(log, "LIVE_POST_LAYOUT")},
            "promotion": {name: list(map(int, counts))
                          for name, *counts in tagged(log, "LIVE_POST_PROMOTE")},
        }
    return rows


def summarize(rows):
    ordinary = rows["ordinary"]
    paired = SNAPSHOT["PAIRED"]["paired_stats"]
    out = {}
    for arm, indexed in rows.items():
        assert indexed.keys() == ordinary.keys()
        common = set.intersection(*(set(row["phases"]) for row in indexed.values()))
        shared = set.intersection(*(set(row["phases"]) for row in ordinary.values()))
        out[arm] = {
            "attempt_patterns": sorted(set(tuple(tuple(a) for a in row["attempts"])
                                           for row in indexed.values())),
            "digest_differences_by_round": {
                i: sorted(name for name, digest in row["inputs"].items()
                          if digest != ordinary[i]["inputs"].get(name))
                for i, row in indexed.items() if row["inputs"]
            },
            "layouts_by_round": {i: row["layouts"] for i, row in indexed.items() if row["layouts"]},
            "promotion_by_round": {i: row["promotion"] for i, row in indexed.items() if row["promotion"]},
            "phases": {
                phase: {
                    key: {"median": round(median(row["phases"][phase][key] for row in indexed.values()), 4),
                          **({"vs_ordinary": paired([r["phases"][phase][key] - ordinary[i]["phases"][phase][key]
                                                     for i, r in indexed.items()])}
                             if arm != "ordinary" and phase in shared and key.endswith("_ms") else {})}
                    for key in ("calls", *COUNTERS)
                }
                for phase in sorted(common)
            },
        }
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    reports = {}
    for path in args.reports:
        rows = read(path)
        reports[path.stem] = {
            "compiler_phases": SNAPSHOT["summarize"](path),
            **({"handoff": summarize(rows)} if any(r["phases"] or r["inputs"] or r["layouts"] or r["promotion"]
                                                  for values in rows.values() for r in values.values()) else {}),
        }
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
