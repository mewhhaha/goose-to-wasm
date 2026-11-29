"""Compare uncached compiler builds in alternating compiler order on frozen inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blot2-rebuilds"))
from measure import ROOT, digest, tree_digest


def cpu_time():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilers", type=Path, nargs="+")
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--blot", type=Path, default=ROOT / "build/blot2-head-probe")
    parser.add_argument("--selfhost", type=Path, default=ROOT / "selfhost")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--opt", choices=["O0", "O2"], default="O0")
    parser.add_argument("--target", choices=["wasm-direct", "native"], default="wasm-direct")
    parser.add_argument("--workload", choices=["Blot2", "selfhost", "both"], default="both")
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.cpu is not None:
        os.sched_setaffinity(0, {args.cpu})
    binaries = [p.resolve() for p in args.compilers]
    workloads = [
        ("Blot2", args.blot / "compiler-goose/src/main.goose", args.stdlib,
         ["--library", "--reachable-program", "--expansion-node-limit", "1000000"]),
        ("selfhost", args.selfhost / "main.goose", ROOT / "stdlib", []),
    ]
    if args.workload != "both":
        workloads = [w for w in workloads if w[0] == args.workload]
    target_flags = ["--target", args.target]
    if args.target == "wasm-direct":
        target_flags += ["--wasm-memory64", "--wasm-max-pages", "65536"]
    report = dict(compilers=[dict(path=str(p), sha256=digest(p)) for p in binaries],
                  blot=tree_digest(args.blot), stdlib=tree_digest(args.stdlib), jobs=args.jobs,
                  selfhost=tree_digest(args.selfhost), selfhost_stdlib=tree_digest(ROOT / "stdlib"),
                  opt=args.opt, target=args.target, affinity=sorted(os.sched_getaffinity(0)), load_start=os.getloadavg(), rows=[])
    rows = report["rows"]
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp) / ("out.wasm" if args.target == "wasm-direct" else "out.c")
        stats = Path(temp) / "stats.json"
        for n in range(args.rounds):
            for step in range(len(binaries)):
                i = (n + step) % len(binaries)
                for workload, entry, stdlib, extra in workloads:
                    cmd = [binaries[i], entry.resolve(), "--stdlib", stdlib.resolve(), *extra,
                           *target_flags,
                           "--jobs", str(args.jobs), "-" + args.opt, "--wasm-stats", stats, "-o", output]
                    cpu, wall = cpu_time(), time.perf_counter()
                    proc = subprocess.run(cmd, check=True, capture_output=True)
                    elapsed, consumed = time.perf_counter() - wall, cpu_time() - cpu
                    phases = json.loads(stats.read_bytes())
                    rows.append(dict(workload=workload, variant=i, round=n, ms=elapsed * 1000,
                                     cpu_ms=consumed * 1000, artifact=digest(output),
                                     stderr=hashlib.sha256(proc.stderr).hexdigest(),
                                     **{k: v for k, v in phases.items() if k.endswith("_ns")}))
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    for workload, *_ in workloads:
        group = [r for r in rows if r["workload"] == workload]
        print(workload, [round(statistics.median(r["ms"] for r in group if r["variant"] == i), 1)
                         for i in range(len(binaries))], flush=True)
        if len({(r["artifact"], r["stderr"]) for r in group}) != 1:
            raise SystemExit(f"{workload} output or diagnostics differed")


if __name__ == "__main__":
    main()
