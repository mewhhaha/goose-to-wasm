"""Alternate fresh Blot2 Wasm64 builds and verify diagnostics and Wasm bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tree(path):
    entries = (f"{p.relative_to(path)}:{sha(p.read_bytes())}\n" for p in sorted(path.rglob("*")) if p.is_file())
    return sha("".join(entries).encode())


def observe(compiler, flags, work, expectation=None, *, rss=False, no_stats=False):
    out = work / "out.wasm"
    stats = work / "stats.json"
    out.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    memory = work / "rss.txt"
    cmd = [compiler, *flags, "-o", out]
    if not no_stats:
        cmd += ["--wasm-stats", stats]
    if rss:
        cmd = [Path(__file__).with_name("time-rss"), memory, *cmd]
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    call = subprocess.run(cmd, cwd=work, capture_output=True, timeout=160)
    wall = (time.perf_counter_ns() - start) / 1e6
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    if call.returncode:
        raise RuntimeError((compiler, call.returncode, call.stderr.decode()[:4000]))
    diag = sha(call.stderr)
    module = sha(out.read_bytes())
    if expectation is not None and (diag, module) != expectation:
        raise RuntimeError((compiler, expectation, (diag, module), call.stderr.decode()[:4000]))
    row = dict(wall_ms=wall, cpu_ms=1000 * (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime),
               wasm=module, diagnostics=diag)
    if rss:
        row["rss_kib"] = int(memory.read_text())
    if no_stats:
        return row
    s = json.loads(stats.read_bytes())
    assert s.get("cache_hit") in {False, None} and not s["life_cache_hit"] and s["life_isl_hits"] == 0
    row.update(parse_ms=s["parse_ns"] / 1e6,
                check_ms=(s["typecheck_ns"] - s["lifetime_ns"]) / 1e6,
                lifetime_ms=s["lifetime_ns"] / 1e6, optimize_ms=s["optimize_ns"] / 1e6,
                backend_ms=s["backend_ns"] / 1e6)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entry", required=True, type=Path)
    p.add_argument("--source-tree", required=True, type=Path)
    p.add_argument("--stdlib", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--plain", action="store_true")
    p.add_argument("--rss", action="store_true")
    p.add_argument("--no-stats", action="store_true")
    p.add_argument("--opt", choices=["0", "2"], default="0")
    p.add_argument("candidate", nargs="+", help="label=/path/to/compiler, control first")
    args = p.parse_args()
    candidates = [(label, Path(filename).resolve()) for label, filename in (v.split("=", 1) for v in args.candidate)]
    flags = [str(args.entry.resolve()), "--stdlib", str(args.stdlib.resolve()), "--target", "wasm-direct",
             "--wasm-memory64", "--wasm-max-pages", "65536", "--jobs", str(args.jobs), "-O" + args.opt]
    if not args.plain:
        flags += ["--library", "--reachable-program", "--expansion-node-limit", "1000000"]
    meta = dict(commands=flags, rss=args.rss, no_stats=args.no_stats, processors=sorted(os.sched_getaffinity(0)), start=os.getloadavg(),
                source=tree(args.source_tree), stdlib=tree(args.stdlib),
                compiler={name: sha(path.read_bytes()) for name, path in candidates})
    rows, expected = [], None
    with tempfile.TemporaryDirectory(prefix="goose-cold-screen-") as work:
        for i in range(args.rounds + 1):
            rotated = candidates[i % len(candidates):] + candidates[:i % len(candidates)]
            if i % 2:
                rotated.reverse()
            for label, path in rotated:
                row = observe(path, flags, Path(work), expected, rss=args.rss, no_stats=args.no_stats)
                expected = (row["diagnostics"], row["wasm"])
                rows.append(dict(round=i, label=label, **row))
            print(f"Round {i}", flush=True)
    keys = [key for key in ("wall_ms", "cpu_ms", "lifetime_ms", "check_ms", "parse_ms", "optimize_ms", "backend_ms", "rss_kib") if key in rows[0]]
    grids = {name: {r["round"]: r for r in rows if r["label"] == name and r["round"] > 0}
             for name, _ in candidates}
    base = grids[candidates[0][0]]
    summary = {}
    for name, grid in grids.items():
        summary[name] = {
            "medians": {key: statistics.median(r[key] for r in grid.values()) for key in keys},
            "paired_delta": {key: statistics.median(r[key] - base[i][key] for i, r in grid.items()) for key in keys},
            "paired_wall_samples": [r["wall_ms"] - base[i]["wall_ms"] for i, r in grid.items()],
        }
    print(json.dumps(summary, indent=2))
    args.out.write_text(json.dumps(dict(**meta, end=os.getloadavg(), summary=summary, rows=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
