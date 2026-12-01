#!/usr/bin/env python3
"""Compare guarded snapshots, launch costs, and cold compiler timings."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("series", nargs="+")
args = parser.parse_args()


def data(name):
    zipped = args.runs / f"{name}.json.gz"
    path = args.runs / f"{name}.json"
    return json.loads(gzip.decompress(zipped.read_bytes()) if zipped.exists() else path.read_bytes())


def quantile_interval(values):
    rng = random.Random(6632)
    draws = sorted(median(rng.choices(values, k=len(values))) for _ in range(30000))
    return [draws[int(len(draws) * q)] for q in (0.025, 0.975)]


def phase_rows(name):
    records = {}
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        for line in trace:
            if line.startswith("RUN "):
                _, arm, jobs, kind, cycle = line.split()
                assert int(jobs) == 8 and kind == "wasm"
                record = records.setdefault((arm, int(cycle)), {})
            elif line.startswith("LIVE_CHECKPOINT_SPAN "):
                _, label, elapsed, user, kernel, faults = line.split()
                if label in ("prefix", "join"):
                    for key, value in (("wall_ms", elapsed), ("user_ms", user), ("system_ms", kernel)):
                        record[f"{label}/{key}"] = int(value) / 1e6
                    record[f"{label}/faults"] = int(faults)
            elif line.startswith(("LIVE_DATA_PAGES serial-after ", "LIVE_DATA_PAGES parallel-after ")):
                _, phase, table, size, rss, huge = line.split()
                record[f"huge-table-{table}-mib"] = int(huge) / 1024
            elif line.startswith("LIVE_MIRROR_COPY "):
                sharded, parts, jobs, ns = map(int, line.split()[1:])
                assert sharded in (0, 1)
                record["copy_ms"] = ns / 1e6
                record["copy_tasks"] = parts
                record["copy_workers"] = jobs
            elif line.startswith("LIVE_INHERIT_HOLES "):
                record["launch_plan_ms"] = int(line.split()[-1]) / 1e6
            elif line.startswith("NATIVE_PACKET "):
                record["last_packet_ms_after_demand"] = int(line.split()[-1]) / 1e6
    return records


def compare(name):
    run = data(name)
    rows = defaultdict(dict)
    for row in run["rows"]:
        assert row["success"] and row["jobs"] == 8 and row["kind"] == "wasm"
        checkpoints = [[0, 1028193, 1], [1, 1028544, 1]] if row["arm"] != "ordinary" else []
        assert row["checkpoints"] == checkpoints
        rows[row["arm"]][row["round"]] = row
    records = phase_rows(name)
    summary = {}
    for mode, samples in rows.items():
        fields = defaultdict(list)
        for cycle in samples:
            for field, value in records[(mode, cycle)].items():
                fields[field].append(value)
        arm = {field: median(values) for field, values in fields.items()}
        arm["wall_ms"] = median(row["wall_ns"] for row in samples.values()) / 1e6
        arm["cpu_pressure_ms"] = median(row["cpu_pressure_us"] for row in samples.values()) / 1000
        reference_names = ["ordinary"] if mode != "ordinary" else []
        if mode not in ("ordinary", "install") and "install" in rows:
            reference_names.append("install")
        if mode.endswith("-sharded"):
            reference_names.append(mode.removesuffix("-sharded"))
        for reference in reference_names:
            base = rows[reference]
            assert base.keys() == samples.keys()
            fields = ("wall_ns", "pure_check_ns", "lifetime_ns")
            raw = {field: [(row[field] - base[cycle][field]) / 1e6 for cycle, row in samples.items()]
                   for field in fields if field in next(iter(samples.values()))}
            arm["minus-" + reference] = {field.removesuffix("_ns"): median(values)
                                          for field, values in raw.items()}
            arm["minus-" + reference].update(
                cold_wins=sum(d < 0 for d in raw["wall_ns"]),
                cold_interval_ms=quantile_interval(raw["wall_ns"]))
        summary[mode] = arm
    return dict(pairs=len(rows["ordinary"]), compiler=run["compiler"], arms=summary)


args.output.write_text(json.dumps({name: compare(name) for name in args.series}, indent=2) + "\n")
