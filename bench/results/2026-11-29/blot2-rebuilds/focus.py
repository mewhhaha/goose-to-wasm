"""Alternate checker variants on frozen Blot2 scalar and structural edits."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
import time

from measure import ROOT, digest, tree_digest


def cpu_seconds():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compilers", nargs="+", type=Path)
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--blot", type=Path, default=ROOT / "build/blot2-head-probe")
    parser.add_argument("--cpu", required=True, type=int)
    parser.add_argument("--rounds", default=9, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    os.sched_setaffinity(0, {args.cpu})
    bins = [p.resolve() for p in args.compilers]
    report = dict(compilers=[dict(path=str(p), sha256=digest(p)) for p in bins],
                  source=tree_digest(args.blot), stdlib=tree_digest(args.stdlib),
                  cpu=args.cpu, load_start=os.getloadavg(), rounds=args.rounds, rows=[])
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        shutil.copytree(args.blot, w / "blot")
        src = w / "blot/compiler-goose/src/main.goose"
        file = src.with_name("compile.goose")
        original = file.read_text()
        split = original.index("{", original.index("fn compile(")) + 1
        for i in range(args.rounds * 2 + 1):
            kind = "prime" if not i else "scalar" if i % 2 else "structural"
            if i:
                body = f" var probe: i64 = {i}; probe += 1; "
                if kind == "structural":
                    items = ", ".join(str(k) for k in range(i + 2))
                    body = f" var p: u8[>..] = [{items}]; var v: u8[>..]& = p; if v.len > 1000 {{ v.push(1); }} "
                file.write_text(original[:split] + body + original[split:])
            seen = set()
            for step in range(len(bins)):
                index = (i // 2 + step) % len(bins)
                cmd = [bins[index], src, "--stdlib", args.stdlib.resolve(), "--check", "--library",
                       "--reachable-program", "--expansion-node-limit", "1000000", "--wasm-memory64",
                       "--wasm-max-pages", "65536", "--jobs", "1", "-O0", "--cache-dir", w / f"cache{index}",
                       "--wasm-stats", w / "stats"]
                cpu, wall = cpu_seconds(), time.perf_counter()
                p = subprocess.run(cmd, capture_output=True, check=True)
                elapsed, consumed = time.perf_counter() - wall, cpu_seconds() - cpu
                stats = json.loads((w / "stats").read_bytes())
                seen.add((p.stderr, stats["functions"], stats["life_isl_hits"], stats["life_cache_hit"]))
                assert kind != "scalar" or stats["life_cache_hit"]
                assert kind != "structural" or stats["life_isl_hits"] > 0
                report["rows"].append(dict(edit=kind, revision=i, variant=index, cpu_ms=consumed * 1000,
                                           wall_ms=elapsed * 1000, lifetime_ms=stats["lifetime_ns"] / 1e6,
                                           pure_ms=(stats["typecheck_ns"] - stats["lifetime_ns"]) / 1e6))
            assert len(seen) == 1
    report["load_end"] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
