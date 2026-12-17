"""Interleave passes with an external-clock control on the native compiler."""

import json
import os
import resource
import subprocess as sp
import sys
import time
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[2]))
from compile_lab import EXPECTED, FLAGS, SOURCE, busy, digest

base, root = (Path(x).resolve() for x in sys.argv[1:3])
os.environ["GOOSEW_DAEMON"] = "0"
work = root / "fixture"
drivers = {"control": base, "phases": root / "phases"}
data = {
    "source": SOURCE,
    "flags": FLAGS + ["auto"],
    "sha256": EXPECTED,
    "compiler": {k: digest(f) for k, f in drivers.items()},
    "runs": [],
}


def run(name, driver):
    env = os.environ.copy()
    if name == "control":
        env["LD_PRELOAD"] = str(root / "control.so")
    out = work / "result.wasm"
    out.unlink(missing_ok=True)
    stats = work / "stats.json"
    stats.unlink(missing_ok=True)
    cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    busy0 = busy()
    start = time.monotonic()
    result = sp.run(
        [driver, *data["flags"], "--wasm-stats", stats, "-o", out],
        cwd=work,
        env=env,
        text=True,
        stderr=sp.PIPE,
        check=True,
    )
    elapsed = time.monotonic() - start
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    other = max(
        0,
        (busy() - busy0 - (cpu.ru_utime + cpu.ru_stime - cpu0.ru_utime - cpu0.ru_stime))
        / elapsed,
    )
    if digest(out) != EXPECTED:
        raise ValueError(f"{name} produced unexpected bytes")
    life = json.loads(stats.read_text())["lifetime_ns"]
    clocks = []
    stages = []
    for row in result.stderr.splitlines():
        if row.startswith("clock "):
            clocks.append(int(row.split()[1]))
        else:
            stages.append(
                dict(
                    zip(
                        [
                            "stage",
                            "cpu_ns",
                            "wall_ns",
                            "instructions",
                            "cycles",
                            "branch_misses",
                            "cache_misses",
                        ],
                        map(int, row.split()),
                        strict=True,
                    )
                )
            )
    if name == "control":
        assert len(clocks) == 7 and clocks[3] - clocks[2] == life and len(stages) == 1
    else:
        assert [x["stage"] for x in stages].count(1) == 1 and stages[-1]["stage"] == 10
    return {"other_cpus": other, "lifetime_ns": life, "stages": stages}


gate = "--quiet" in sys.argv
cap = min(2, len(os.sched_getaffinity(0)) / 8)
data.update(gated=gate, cap=cap, rejected=[], skipped=0)
file = root / ("clean.json" if gate else "measure.json")
deadline = time.monotonic() + 120
while len(data["runs"]) < 8:
    if gate:
        if time.monotonic() > deadline:
            break
        t = time.monotonic()
        initial = busy()
        time.sleep(0.35)
        if (busy() - initial) / (time.monotonic() - t) > cap:
            data["skipped"] += 1
            continue
    i = len(data["runs"])
    pair = {k: run(k, drivers[k]) for k in list(drivers)[:: (-1) ** i]}
    ok = not gate or all(r["other_cpus"] <= cap for r in pair.values())
    data["runs" if ok else "rejected"].append(pair)
    print(
        i,
        ok,
        [
            (k, round(r["lifetime_ns"] / 1e6, 2), round(r["other_cpus"], 2))
            for k, r in pair.items()
        ],
        flush=True,
    )
file.write_text(json.dumps(data, indent=1) + "\n")
if len(data["runs"]) != 8:
    raise SystemExit("Load gate timed out")
