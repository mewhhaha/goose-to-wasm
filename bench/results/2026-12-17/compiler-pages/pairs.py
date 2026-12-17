"""Measure the v2026.6-7 Linux driver and profiled candidates on frozen inputs."""

import subprocess
import argparse
import itertools
import json
import os
import platform
import random
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path.cwd() / "bench/results/2026-12-17/direct-wasm64"))
from baseline import FLAGS, MODULES, SOURCE, ROOT, cpu, digest, prepare

LIMIT = min(2.0, len(os.sched_getaffinity(0)) / 8)


def quiet():
    t0 = time.monotonic()
    busy = cpu()[1]
    time.sleep(0.35)
    return (cpu()[1] - busy) / (time.monotonic() - t0) <= LIMIT


def trial(tool, expected, flags):
    target = Path("result.wasm")
    target.unlink(missing_ok=True)
    c0, b0 = cpu()
    start = time.monotonic()
    proc = subprocess.Popen([tool, *flags, "-o", target], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    _, status, r = os.wait4(proc.pid, 0)
    elapsed = time.monotonic() - start
    c1, b1 = cpu()
    proc.returncode = os.waitstatus_to_exitcode(status)
    if proc.returncode:
        raise RuntimeError(f"{tool} failed with {proc.returncode}")
    if digest(target) != expected:
        raise ValueError("Unexpected Wasm digest")
    return dict(
        minor=r.ru_minflt,
        rss_kib=r.ru_maxrss,
        sys_ms=round(1000 * r.ru_stime, 3),
        ms=round(1000 * elapsed, 3),
        cpu_ms=round(1000 * (c1 - c0), 3),
        other_cpus=round((b1 - b0 - (c1 - c0)) / elapsed, 2),
    )


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("output", type=Path)
p.add_argument("builds", nargs="+", help="name=path/to/compiler")
p.add_argument("--timeout", type=int, default=600)
p.add_argument("--hosted", action="store_true")
p.add_argument("--instructions", action="store_true")
p.add_argument("--rounds", type=int, default=12)
p.add_argument("--jobs", default="auto")
args = p.parse_args()
tools = {k: Path(v).resolve(strict=True) for k, v in (s.split("=", 1) for s in args.builds)}
out = args.output.resolve()
assert not out.exists() and 2 <= len(tools) <= 3
flags = [*FLAGS[:-1], args.jobs]
expected = MODULES["v2026.6-6"]
data = dict(
    source=SOURCE,
    flags=flags,
    wasm_sha256=expected,
    cpu=next(
        line.split(":", 1)[1].strip()
        for line in Path("/proc/cpuinfo").read_text().splitlines()
        if line.startswith("model name")
    ),
    affinity=sorted(os.sched_getaffinity(0)),
    host=platform.platform(),
    compiler_sha256={k: digest(v) for k, v in tools.items()},
    other_cpus_limit=None if args.instructions else LIMIT,
    rounds=args.rounds,
    trials=[],
)
orders = list(itertools.permutations(tools))
assert args.rounds % len(orders) == 0
rng = random.Random(96)
data["thp_policy"] = (
    Path("/sys/kernel/mm/transparent_hugepage/enabled").read_text().strip()
    if Path("/sys/kernel/mm/transparent_hugepage/enabled").exists()
    else "unknown"
)


def save():
    out.write_text(json.dumps(data, indent=1) + "\n")


with tempfile.TemporaryDirectory() as work:
    prepare(work)
    for exe in tools.values():
        trial(exe, expected, flags)
    save()
    deadline = time.monotonic() + args.timeout
    accepted = 0
    for _ in range(args.rounds // len(orders)):
        rng.shuffle(orders)
        for order in orders:
            while True:
                if time.monotonic() >= deadline:
                    sys.exit(f"Timed out with {accepted} matched rounds")
                if not args.instructions and not quiet():
                    continue
                builds = {k: trial(tools[k], expected, flags) for k in order}
                ok = args.instructions or all(r["other_cpus"] <= LIMIT for r in builds.values())
                data["trials"].append(dict(accepted=ok, builds=builds))
                save()
                accepted += int(ok)
                print(
                    accepted,
                    len(data["trials"]),
                    [(k, v["ms"], v["other_cpus"]) for k, v in builds.items()],
                    flush=True,
                )
                if ok:
                    break
    os.chdir(ROOT)
sample = [t["builds"] for t in data["trials"] if t["accepted"]]
for k in tools:
    print(k, {m: median(t[k][m] for t in sample) for m in sample[0][k]})
