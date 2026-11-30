"""Measure and verify ordered state changes on frozen Blot2."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def run(cmd, mode, output, compare_pages=False, lease=False):
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("GOOSE_DELTA_") or k.startswith("GOOSE_CHECK_"))}
    if mode is not None:
        env["GOOSE_DELTA_CALLS"] = mode
        if lease:
            env["GOOSE_DELTA_LEASE"] = "1"
        if compare_pages:
            env["GOOSE_DELTA_COMPARE_PAGES"] = "1"
    begin = time.perf_counter_ns()
    with output.open("wb") as stream:
        process = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.PIPE, timeout=180)
    wall = time.perf_counter_ns() - begin
    assert process.returncode == 0, (mode, process.returncode, process.stderr[-1200:].decode())
    trace = []
    handoffs = []
    other = []
    for line in process.stderr.splitlines(keepends=True):
        prefix, _, rest = line.partition(b" ")
        if prefix == b"DELTA_APPLIED":
            keys = ("call", "callee", "total_ns", "clear_ns", "check_ns", "pack_ns",
                    "apply_ns", "transfer_bytes", "data_bytes", "ranges", "live_bytes",
                    "sampled_bytes", "appended_bytes")
            handoffs.append(dict(zip(keys, map(int, rest.split()), strict=True)))
        elif prefix == b"DELTA_TRACE":
            keys = ("call", "callee", "depth", "ns", "nested_ns")
            trace.append(dict(zip(keys, map(int, rest.split()), strict=True)))
        else:
            other.append(line)
    return {
        "wall_ns": wall,
        "output_sha256": hashlib.file_digest(output.open("rb"), "sha256").hexdigest(),
        "stderr_sha256": hashlib.sha256(b"".join(other)).hexdigest(),
        "handoffs": handoffs,
        "trace": trace,
    }, process.stderr


def same(expected, actual):
    for key in ("output_sha256", "stderr_sha256"):
        assert expected[key] == actual[key], (key, expected[key], actual[key])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", type=Path, required=True)
    p.add_argument("--entry", type=Path, required=True)
    p.add_argument("--stdlib", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--calls", type=str)
    p.add_argument("--compare-pages", action="store_true")
    p.add_argument("--lease", action="store_true")
    p.add_argument("--control-output", type=str,
                   default="07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa")
    args = p.parse_args()
    base = [str(args.compiler.resolve()), str(args.entry.resolve()),
            "--stdlib", str(args.stdlib.resolve()), "--target", "wasm-direct",
            "--wasm-memory64", "--wasm-max-pages", "65536", "--library", "--reachable-program",
            "--expansion-node-limit", "1000000", "-O0"]
    result = {
        "binary": hashlib.file_digest(args.compiler.open("rb"), "sha256").hexdigest(),
        "affinity": sorted(os.sched_getaffinity(0)),
        "load_before": list(os.getloadavg()),
        "flags": base[1:],
        "calls": args.calls,
        "compare_pages": args.compare_pages,
        "lease": args.lease,
        "trials": [],
    }
    with tempfile.TemporaryDirectory(prefix="goose-checking-delta-") as tmp:
        work = Path(tmp)
        wasm = work / "blot.wasm"
        ir = work / "ir.json"
        stats_file = work / "stats.json"
        def build(jobs=8, mode=None, dump=False, stats=False):
            cmd = base + ["--jobs", str(jobs)]
            if stats:
                cmd += ["--wasm-stats", str(stats_file)]
            if dump:
                cmd += ["--dump-ir"]
            else:
                cmd += ["-o", str(wasm)]
            row, log = run(cmd, mode, ir if dump else work / "stdout", args.compare_pages, args.lease)
            if not dump:
                row["output_sha256"] = hashlib.file_digest(wasm.open("rb"), "sha256").hexdigest()
            if stats:
                stats_row = json.loads(stats_file.read_text())
                for key in ("typecheck_ns", "lifetime_ns", "parse_ns", "backend_ns"):
                    row[key] = stats_row[key]
                row["checking_ns"] = row["typecheck_ns"] - row["lifetime_ns"]
            return row, log

        control, _ = build()
        assert control["output_sha256"] == args.control_output
        assert control["stderr_sha256"] == "5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd"
        result["control"] = control
        trace, log = build(mode="trace")
        same(control, trace)
        assert trace["trace"]
        result["trace"] = trace["trace"]
        with gzip.open(args.out.with_suffix(".trace.log.gz"), "wb") as stream:
            stream.write(log)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        if args.calls is None:
            return

        expected_calls = set(map(int, args.calls.split(",")))

        def assert_published(row):
            assert {event["call"] for event in row["handoffs"]} == expected_calls, row["handoffs"]

        for jobs in (1, 8):
            expected, _ = build(jobs=jobs, dump=True)
            assert expected["output_sha256"] == "31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e"
            row, _ = build(jobs=jobs, mode=args.calls, dump=True)
            same(expected, row)
            assert_published(row)
            result.setdefault("ir", []).append({"jobs": jobs, **row})
            row, _ = build(jobs=jobs, mode=args.calls)
            same(control, row)
            assert_published(row)
            result.setdefault("wasm", []).append({"jobs": jobs, **row})

        for rep in range(args.rounds + 1):
            rows = {}
            for mode in ([None, args.calls] if rep % 2 == 0 else [args.calls, None]):
                row, _ = build(mode=mode, stats=True)
                same(control, row)
                if mode is not None:
                    assert_published(row)
                rows["control" if mode is None else "candidate"] = row
            result["trials"].append(rows)
            print(rep, round(rows["control"]["wall_ns"] / 1e6, 2),
                  round(rows["candidate"]["wall_ns"] / 1e6, 2), len(rows["candidate"]["handoffs"]), flush=True)
        result["median_paired_ns"] = {
            key: statistics.median(row["candidate"][key] - row["control"][key] for row in result["trials"][1:])
            for key in ("wall_ns", "checking_ns", "lifetime_ns")
        }
        result["load_after"] = list(os.getloadavg())
        args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
