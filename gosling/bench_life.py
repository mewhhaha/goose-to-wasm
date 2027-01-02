#!/usr/bin/env python3
"""Compare two goosew builds on identical inputs, bypassing compiler fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def ring(size):
    # Return the second parameter only after the summary travels round the cycle.
    lines = []
    for i in range(size):
        seed = "if n <= 0 { return a; }" if i == 0 else ""
        swap = "if n == 7 { return step0(n - 2, b, a); }" if i == size - 1 else ""
        lines.append(f"""recursive fn step{i}(n: i64, a: i64&, b: i64&) -> i64& {{
    {seed}
    {swap}
    let next_depth = n - 1;
    return step{(i + 1) % size}(next_depth, a, b);
}}""")
    return "\n".join(lines) + f"""
fn main() {{
    var left: i64[>..] = [11]; var right: i64[>..] = [22]; var other: i64[>..] = [33];
    let r: i64& = step0({size + 6}, left[0], right[0]);
    other.clear();
    print(r);
}}
"""


def compile_once(compiler, source, flags, jobs, output):
    import resource

    output.unlink(missing_ok=True)
    command = [compiler, "--gosling", source, "--stdlib", ROOT / "stdlib", "--jobs", str(jobs),
               "--stats", "-o", output, *flags]
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    run = subprocess.run(command, capture_output=True, timeout=120)
    wall = (time.perf_counter_ns() - start) / 1e6
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime
    if run.returncode:
        raise RuntimeError(f"{command}: {run.returncode}\n{run.stderr.decode()[-2000:]}")
    stats = run.stdout.decode()
    actual = int(re.search(r" us by (\d+),", stats)[1])
    order, check = map(int, re.search(r"lifetimes (\d+) \+ (\d+) us", stats).groups())
    return (hashlib.sha256(output.read_bytes()).hexdigest(), run.stderr), {
        "actual_jobs": actual, "cpu_ms": round(cpu * 1000, 3), "order_ms": order / 1000, "check_ms": check / 1000,
        "lifetime_ms": (order + check) / 1000, "wall_ms": wall,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--squid", type=Path, help="frozen compiler-goose/src/main.goose")
    parser.add_argument("--rings-only", action="store_true", help="repeat only the synthetic cycles")
    parser.add_argument("--pairs", type=int, default=8)
    parser.add_argument("--jobs", nargs="+", type=int, default=[1, 4])
    args = parser.parse_args()
    if any(j < 1 for j in args.jobs):
        parser.error("job counts must be positive")
    if args.pairs < 1:
        parser.error("need at least one measured pair")
    compilers = [("scan", args.baseline.resolve()), ("worklist", args.candidate.resolve())]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        cases = [("selfhost", ROOT / "selfhost/main.goose", [])]
        if args.squid:
            cases.append(("squid", args.squid.resolve(), ["--library"]))
        if args.rings_only:
            cases.clear()
        for size in (190, 2048):
            path = work / f"ring{size}.goose"
            path.write_text(ring(size))
            cases.append((path.stem, path, []))
        for name, source, flags in cases:
            expected = None
            for jobs in args.jobs:
                # The smaller ring is below Gosling's parallelism threshold.
                if jobs > 1 and name == "ring190":
                    continue
                samples = {key: [] for key, _ in compilers}
                fallbacks = []
                for pair in range(-1, args.pairs):
                    rows = {}
                    for key, compiler in (compilers if pair % 2 == 0 else reversed(compilers)):
                        result, row = compile_once(compiler, source, flags, jobs, work / "out.wasm")
                        if expected is None:
                            expected = result
                        if result != expected:
                            raise RuntimeError(f"{name}, {key}, {jobs} jobs: module or diagnostics differ")
                        rows[key] = row
                    if any(row["actual_jobs"] != jobs for row in rows.values()):
                        # Keep both observations but never time a retry as a parallel pair.
                        fallbacks.append(dict(pair=pair, **rows))
                    elif pair >= 0:
                        for key, row in rows.items():
                            samples[key].append(row)
                medians = {k: {field: median(row[field] for row in rows) for field in rows[0]}
                           for k, rows in samples.items() if rows}
                print(json.dumps(dict(case=name, jobs=jobs, sha256=expected[0], medians=medians,
                                      samples=samples, fallbacks=fallbacks)), flush=True)


if __name__ == "__main__":
    main()
