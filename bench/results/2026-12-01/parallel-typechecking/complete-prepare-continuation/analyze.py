#!/usr/bin/env python3
"""Measure continuing receipt readiness and compare the selected root lists."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("series", nargs="+")
parser.add_argument("--overlap-series", action="append", default=[])
args = parser.parse_args()


def data(name):
    zipped = args.runs / f"{name}.json.gz"
    path = args.runs / f"{name}.json"
    return json.loads(gzip.decompress(zipped.read_bytes()) if zipped.exists() else path.read_bytes())


def summarize(name):
    run = data(name)
    stages = ("late_ms", "check_ms",
              "after_complete_body_ms" if name in args.overlap_series else "after_complete_packet_ms",
              "pack_ms", "ordered_body_ms", "packet_mib",
              "bodies_in_complete_worker", "continuing_bodies", "ready_at_demand")
    samples = {}
    roots = defaultdict(list)
    growth = defaultdict(dict)
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        for line in trace:
            words = line.split()
            if not words:
                continue
            if words[0] == "RUN":
                _, arm, jobs, kind, cycle = words
                assert int(jobs) == 8 and kind == "wasm"
                key = (arm, int(cycle))
            if words[0] == "LIVE_CONTINUE_READY":
                assert key not in samples
                values = list(map(int, words[1:]))
                samples[key] = dict(zip(stages, [n / 1e6 for n in values[:5]] +
                                       [values[5] / 2**20] + values[6:], strict=True))
            elif words[0] == "LIVE_CONTINUE_ROOTS":
                phase, symbol, worker, ordered, common, left, right = map(int, words[1:])
                roots[key].append(dict(phase=phase, symbol=symbol, worker=worker,
                                       ordered=ordered, common=common,
                                       worker_difference=left, ordered_difference=right))
            elif words[0] == "LIVE_CONTINUE_GROWTH":
                domain, w0, w1, p0, p1 = map(int, words[1:])
                growth[key][domain] = [w1-w0, p1-p0]
    groups = defaultdict(list)
    for row in run["rows"]:
        assert row["success"] and row["jobs"] == 8 and row["kind"] == "wasm"
        if row["arm"] == "ordinary":
            assert not row["checkpoints"]
            continue
        assert row["checkpoints"] == [[0, 1028193, 1], [1, 1037136, 1]]
        key = (row["arm"], row["round"])
        assert len(roots[key]) == 4 and len(growth[key]) == 22
        groups[row["arm"]].append(key)
    out = {}
    for mode, keys in groups.items():
        out[mode] = {
            "runs": len(keys),
            "medians": {stage: median(samples[key][stage] for key in keys) for stage in stages},
            "ready_count": sum(samples[key]["ready_at_demand"] for key in keys),
            "root_lists_matching": sum(row["common"] == row["ordered"] == row["worker"]
                                        for key in keys for row in roots[key]),
            "compared_root_lists": len(keys) * 4,
            "root_lists": [roots[key] for key in keys],
            "node_growth_worker_and_ordered": [growth[key][0] for key in keys],
            "specialization_growth_worker_and_ordered": [growth[key][8] for key in keys],
        }
    first = ("install", "install-delta", "install-overlap")
    if len(groups) == 2:
        left, right = [name for name in first if name in groups]
        pairs = [(samples[(left, cycle)], samples[(right, cycle)]) for _, cycle in groups[left]]
        out["paired_right_minus_left"] = {
            "control": left, "candidate": right,
            **{stage: median(b[stage] - a[stage] for a, b in pairs) for stage in stages},
        }
    return out


args.output.write_text(json.dumps({name: summarize(name) for name in args.series}, indent=2) + "\n")
