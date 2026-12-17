"""Balance each position and order for the two prototypes and Snapshot 97."""

import itertools
import json
import os
import subprocess as sp
import sys
import time
from pathlib import Path
from statistics import median

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[2]))
from compile_lab import EXPECTED, FLAGS, SOURCE, busy, digest, measure

root, base = (Path(arg).resolve() for arg in sys.argv[1:3])
mode = sys.argv[3]
work = root / "fixture"
drivers = {
    "base": base,
    "version": root / "version/candidate",
    "work": root / "work/candidate",
}
orders = list(itertools.permutations(drivers))
flags = FLAGS + ["auto"]
quiet = mode == "quiet"
profile = mode == "lifetime"
assert mode in ("quiet", "lifetime", "ungated")
if profile:
    sp.run(
        [
            "clang-23",
            "-std=gnu11",
            "-O2",
            "-Wall",
            "-Werror",
            "-fPIC",
            "-shared",
            here.parent / "lifetime-profile/control.c",
            "-ldl",
            "-o",
            root / "control.so",
        ],
        check=True,
    )


def run(exe):
    if not profile:
        return measure(exe, flags, work, EXPECTED)
    out = work / "lifetime.wasm"
    out.unlink(missing_ok=True)
    stats = work / "stats.json"
    stats.unlink(missing_ok=True)
    proc = sp.run(
        [exe, *flags, "--wasm-stats", stats, "-o", out],
        cwd=work,
        env=dict(os.environ, GOOSEW_DAEMON="0", LD_PRELOAD=str(root / "control.so")),
        capture_output=True,
        check=True,
        text=True,
    )
    if digest(out) != EXPECTED:
        raise ValueError(exe)
    clocks = []
    stages = []
    for row in proc.stderr.splitlines():
        if row.startswith("clock "):
            clocks.append(int(row.split()[1]))
        else:
            stages.append(list(map(int, row.split())))
    assert (
        len(clocks) == 7
        and len(stages) == 1
        and clocks[3] - clocks[2] == json.loads(stats.read_text())["lifetime_ns"]
    )
    _stage, cpu, wall, ins, cycles, branches, cache = stages[0]
    return {
        "cpu_ms": cpu / 1e6,
        "wall_ms": wall / 1e6,
        "instructions": ins,
        "cycles": cycles,
        "branch_misses": branches,
        "cache_misses": cache,
    }


limit = min(2, len(os.sched_getaffinity(0)) / 8)
requested = int(sys.argv[4])
report = root / (mode + ".json")
rows = []
data = {
    "mode": mode,
    "flags": flags,
    "source": SOURCE,
    "sha256": EXPECTED,
    "tools": {k: digest(v) for k, v in drivers.items()},
    "affinity": sorted(os.sched_getaffinity(0)),
    "cap": limit if quiet else None,
    "requested": requested,
    "rounds": rows,
    "skipped": 0,
    "rejected": [],
    "warmup": {k: run(v) for k, v in drivers.items()},
}
deadline = time.monotonic() + float(sys.argv[5] if len(sys.argv) > 5 else 120)
while len(rows) < requested:
    if quiet:
        if time.monotonic() > deadline:
            break
        t = time.monotonic()
        before = busy()
        time.sleep(0.35)
        if (busy() - before) / (time.monotonic() - t) > limit:
            data["skipped"] += 1
            continue
    triple = {k: run(drivers[k]) for k in orders[len(rows) % len(orders)]}
    keep = not quiet or all(v["other_cpus"] <= limit for v in triple.values())
    (rows if keep else data["rejected"]).append(triple)
    print(
        len(rows),
        keep,
        *(f"{k} {v['wall_ms']:.2f}" for k, v in triple.items()),
        flush=True,
    )
    report.write_text(json.dumps(data, indent=1) + "\n")
data["complete"] = len(rows) == requested
if rows:
    fields = ["cpu_ms", "wall_ms", "instructions"] + (
        ["cycles", "branch_misses", "cache_misses"]
        if profile
        else ["other_cpus", "rss_kib"]
    )
    medians = {k: {m: median(r[k][m] for r in rows) for m in fields} for k in drivers}
    changes = {
        k: {
            m: median(100 * (1 - r[k][m] / r["base"][m]) for r in rows)
            for m in fields
            if m != "other_cpus"
        }
        for k in ["version", "work"]
    }
    data.update(
        medians=medians,
        paired_reduction_pct=changes,
        faster={
            k: sum(r[k]["wall_ms"] < r["base"]["wall_ms"] for r in rows)
            for k in changes
        },
    )
    print(medians, changes, flush=True)
report.write_text(json.dumps(data, indent=1) + "\n")
