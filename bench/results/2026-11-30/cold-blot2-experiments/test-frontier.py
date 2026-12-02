"""Measure whether the frozen repeated-activation counterfactual preserves outputs."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time


def hash_data(data):
    return hashlib.sha256(data).hexdigest()


def run(binary, plans, name, flags, scratch, fingerprints):
    out = scratch / "out.wasm"
    stats = scratch / "stats.json"
    out.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    env = dict(os.environ)
    if name not in {"full", "full-repeat"}:
        env["GOOSE_FRONTIER_PLAN"] = str(plans / name)
    if fingerprints:
        env["GOOSE_FRONTIER_FINGERPRINT"] = "1"
    start_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter()
    try:
        proc = subprocess.run([binary, *flags, "-o", out, "--wasm-stats", stats], cwd=scratch, env=env,
                              capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        return dict(name=name, timed_out=True, wall_ms=30000)
    wall_ms = (time.perf_counter() - start) * 1000
    end_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
    stderr, fps, skip = [], [], None
    for line in proc.stderr.splitlines(keepends=True):
        if line.startswith(b"LIFEFP "):
            fps.append(line.decode().rstrip())
        elif line.startswith(b"FRONTIER "):
            skip = int(line.split()[1])
        else:
            stderr.append(line)
    result = dict(name=name, wall_ms=wall_ms,
                  cpu_ms=1000*(end_cpu.ru_utime+end_cpu.ru_stime-start_cpu.ru_utime-start_cpu.ru_stime),
                  exit=proc.returncode, skip=skip or 0, fingerprints=fps, diagnostics=hash_data(b"".join(stderr)),
                  wasm=hash_data(out.read_bytes()) if out.is_file() else None)
    if proc.returncode != 0:
        result["diagnostic_tail"] = b"".join(stderr).decode(errors="replace")[-2000:]
    if stats.is_file():
        phases = json.loads(stats.read_text())
        result["lifetime_ms"] = phases["lifetime_ns"] / 1e6
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe", type=Path, required=True)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--stdlib", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--modes", nargs="+", default=["full", "full-repeat", "unchanged", "readonly", "invisible"])
    args = p.parse_args()
    binary = args.probe.resolve()
    flags = [args.entry.resolve(), "--stdlib", args.stdlib.resolve(), "--target", "wasm-direct", "--wasm-memory64",
             "--wasm-max-pages", "65536", "--library", "--reachable-program", "--expansion-node-limit", "1000000",
             "--jobs", "8", "-O0"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="goose-frontier-") as tmp:
        work = Path(tmp)
        correctness = [run(binary, binary.parent / "plans", name, flags, work, True) for name in args.modes]
        for i in range(args.rounds + 1):
            order = args.modes[i % len(args.modes):] + args.modes[:i % len(args.modes)]
            if i % 2:
                order.reverse()
            for name in order:
                rows.append(dict(round=i, **run(binary, binary.parent / "plans", name, flags, work, False)))
    medians = defaultdict(dict)
    series = {name: {r["round"]: r for r in rows if r["round"] > 0 and r["name"] == name}
              for name in args.modes}
    for name, group in series.items():
        for key in ("wall_ms", "cpu_ms", "lifetime_ms"):
            if group and all(key in row for row in group.values()):
                medians[name][key] = statistics.median(r[key] for r in group.values())
                medians[name][key + "_paired_delta"] = statistics.median(
                    r[key] - series["full"][i][key] for i,r in group.items())
    args.output.write_text(json.dumps(dict(probe=hash_data(binary.read_bytes()), checks=correctness,
                                          rows=rows, medians=medians), indent=2) + "\n")
    for row in correctness:
        base = correctness[0]
        print(row["name"], row.get("exit"), row.get("skip"),
              [row.get(k) == base.get(k) for k in ["wasm", "diagnostics", "fingerprints"]])
    print(medians)


if __name__ == "__main__":
    main()
