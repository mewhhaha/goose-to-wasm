#!/usr/bin/env python3
"""Attribute sampled coordinator faults to compiler instructions and phase windows."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
from pathlib import Path
import runpy
import struct
import subprocess


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("compiler", type=Path)
parser.add_argument("report", type=Path)
parser.add_argument("samples", type=Path)
parser.add_argument("--region-bytes", type=int, default=2047 << 20,
                    help="Native data-stack reservation minus its guard range")
parser.add_argument("--reset-capture", action="store_true", help="Correct the original slot-16 trace label")
args = parser.parse_args()

verify = runpy.run_path(str(Path(__file__).parent / "../prepared-node-mirror/summary.py"))
symbols = {}
for line in subprocess.check_output(["nm", "-n", "--defined-only", args.compiler], text=True).splitlines():
    fields = line.split()
    if len(fields) == 3 and fields[1] in {"T", "t", "W", "w"}:
        address, _, name = fields
        symbols[int(address, 16)] = name
addresses = sorted(symbols)


def describe(ip):
    if ip < addresses[0] or ip >= addresses[-1] + 65536:
        return "outside compiler text"
    return symbols[addresses[bisect_right(addresses, ip) - 1]]


results = []
for expected, row, log in verify["traces"](args.report):
    verify["verify"](expected, row | {"arm": "ordinary"} if row["arm"] == "ordinary-copy-control" else row, log)
    tagged = verify["tagged"]
    [(pid, base, count, lost)] = tagged(log, "LIVE_POST_FAULT_FILE")
    assert lost == "0", (pid, lost)
    loader_base = int(base, 16)
    records = (args.samples / f"{pid}.faults").read_bytes()
    assert len(records) == int(count) * 24
    scratch = {}
    for point, name, address, _, _, _ in tagged(log, "LIVE_POST_SCRATCH"):
        start = int(address, 16)
        if point == "leave" and start:
            if args.reset_capture and name == "effects":
                name = "failures"
            scratch[name] = (start, start + args.region_bytes)
    ordered_spans = sorted(scratch.values())
    assert all(prev[1] <= curr[0] for prev, curr in zip(ordered_spans, ordered_spans[1:]))
    windows = []
    for (phase, end), (reported_phase, elapsed, *_) in zip(
            tagged(log, "LIVE_POST_FAULT_MARK"), tagged(log, "LIVE_POST_PHASE"), strict=True):
        assert phase == reported_phase
        end_ns = int(end)
        windows.append((phase, end_ns - int(elapsed), end_ns))

    faults = {}
    with_address = 0
    for ip, time, address in struct.iter_unpack("<QQQ", records):
        with_address += bool(address)
        for phase, begin, end in windows:
            if phase == "total" or not begin <= time <= end:
                continue
            namespace = faults.setdefault(phase, (Counter(), Counter(), Counter(), Counter()))
            offset = ip - loader_base
            symbol = describe(offset)
            namespace[0][symbol] += 1
            namespace[1][(symbol, f"{offset:#x}")] += 1
            namespace[2][address >> 21] += 1
            for name, (start, stop) in scratch.items():
                if start <= address < stop:
                    namespace[3][name] += 1
    results.append({
        "arm": row["arm"], "round": row["round"], "samples": int(count), "with_address": with_address,
        "phases": {phase: {"total": sum(freq.values()), "instructions": ips.most_common(16),
                           "symbols": freq.most_common(16), "two_mib_windows": len(regions),
                           "largest_window": max(regions.values()), "scratch_arrays": dict(arrays)}
                   for phase, (freq, ips, regions, arrays) in faults.items()},
    })
print(json.dumps(results, indent=2))
