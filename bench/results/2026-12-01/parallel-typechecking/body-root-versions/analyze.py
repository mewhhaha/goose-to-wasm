#!/usr/bin/env python3
"""Compare matched cold runs and inspect the prepare audit and join profile."""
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
args = parser.parse_args()


def data(name):
    zipped = args.runs / f"{name}.json.gz"
    path = args.runs / f"{name}.json"
    return json.loads(gzip.decompress(zipped.read_bytes()) if zipped.exists() else path.read_bytes())


def lines(name):
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        yield from trace


def pair(name):
    run = data(name)
    groups = defaultdict(dict)
    for row in run["rows"]:
        assert row["success"] and row["round"] >= 0
        assert row["jobs"] == 8 and row["kind"] == "wasm"
        assert row["checkpoints"] == ([[0, 1028193, 1], [1, 1028544, 1]]
                                       if row["arm"] == "install" else [])
        assert row["arm"] not in groups[row["round"]]
        groups[row["round"]][row["arm"]] = row
    return run, list(groups.values())


def differences(rows, field):
    return [(pairing["install"][field] - pairing["ordinary"][field]) / 1e6
            for pairing in rows]


def interval(groups):
    rng = random.Random(147)
    draws = [median([item for group in groups
                     for item in rng.choices(group, k=len(group))])
             for _ in range(30000)]
    draws.sort()
    return [draws[int(len(draws) * q)] for q in (0.025, 0.975)]


def cold(rows):
    ds = differences(rows, "wall_ns")
    return dict(pairs=len(ds), wins=sum(d < 0 for d in ds), paired_ms=median(ds),
                ordinary_ms=median(r["ordinary"]["wall_ns"] for r in rows) / 1e6,
                install_ms=median(r["install"]["wall_ns"] for r in rows) / 1e6)


first, first_pairs = pair("timing-first")
repeat, repeat_pairs = pair("timing-repeat")
profile, phase_pairs = pair("timing-phases")
assert first["compiler"] == repeat["compiler"] == profile["compiler"]
assert first["plain_output"] and repeat["plain_output"] and not profile["plain_output"]
series = [differences(first_pairs, "wall_ns"), differences(repeat_pairs, "wall_ns")]
cold_results = dict(
    first={**cold(first_pairs), "interval_ms": interval(series[:1])},
    repeat={**cold(repeat_pairs), "interval_ms": interval(series[1:])},
    combined={**cold(first_pairs + repeat_pairs), "interval_ms": interval(series)},
)
phases = {field.removesuffix("_ns"): median(differences(phase_pairs, field))
          for field in ("wall_ns", "parse_ns", "pure_check_ns", "lifetime_ns",
                        "optimize_ns", "backend_ns")}

joins = defaultdict(list)
chunks = defaultdict(list)
for line in lines("timing-phases"):
    if line.startswith("RUN "):
        for key, times in chunks.items():
            joins[key].append(sum(times))
        chunks.clear()
    if line.startswith("LIVE_MERGE_PART "):
        _, stage, phase, _, duration = line.split()
        chunks[f"{stage}/{phase}"].append(int(duration) / 1e6)
for key, times in chunks.items():
    joins[key].append(sum(times))

root_audit = list(lines("verified"))
ordered_bodies = sum(line.startswith("LIVE_PREP_EVENT S ") and line.split()[4] == "1"
                     for line in root_audit)
roots = [line for line in root_audit if line.startswith("LIVE_PREP_ROOT_COHORT ")]
assert len(roots) == 0
proof = data("install-proof")
assert proof["compiler"] == profile["compiler"]
assert {(row["jobs"], row["kind"]) for row in proof["rows"]} == {
    (jobs, kind) for jobs in (1, 4, 8) for kind in ("ir", "wasm")
}
assert all(row["success"] for row in proof["rows"])

result = dict(compiler=profile["compiler"], prepare_ordered_body_events=ordered_bodies,
              audited_root_list_differences=len(roots), cold=cold_results,
              profiled_paired_ms=phases,
              profiled_join_parts_ms={key: median(rows) for key, rows in joins.items()})
args.output.write_text(json.dumps(result, indent=2) + "\n")
