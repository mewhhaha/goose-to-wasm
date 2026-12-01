#!/usr/bin/env python3
"""Measure a direct Blot2 build launch from the ordinary coordinator."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("compiler", type=Path)
cli.add_argument("entry", type=Path)
cli.add_argument("stdlib", type=Path)
cli.add_argument("fixtures", type=Path)
cli.add_argument("out", type=Path)
cli.add_argument("--launch", type=int, action="append", default=[])
cli.add_argument("--cuts", action="store_true")
cli.add_argument("--project", action="store_true")
cli.add_argument("--try-plan", action="store_true")
cli.add_argument("--clock", action="store_true")
cli.add_argument("--split", action="store_true")
cli.add_argument("--compare-split", action="store_true")
cli.add_argument("--no-audit", action="store_true")
cli.add_argument("--no-peers", action="store_true")
cli.add_argument("--allow-rejected", action="store_true")
cli.add_argument("--without-baseline", action="store_true")
cli.add_argument("--inspect-appends", action="store_true")
cli.add_argument("--trace-frames", action="store_true")
cli.add_argument("--trace-cycles", action="store_true")
cli.add_argument("--peer-wait-us", type=int, default=12000)
cli.add_argument("--inherited", type=int, action="append")
cli.add_argument("--peer-function", type=int, action="append")
cli.add_argument("--peer-return-roots", type=int)
cli.add_argument("--late-receipts", action="store_true")
cli.add_argument("--rounds", type=int, default=1)
cli.add_argument("--jobs", type=int, default=8)
cli.add_argument("--ir", action="store_true")
args = cli.parse_args()
assert args.launch or args.cuts or args.clock
assert not args.project or args.launch
assert not args.compare_split or (args.launch and not args.split)
assert args.peer_return_roots is None or args.peer_return_roots in (args.peer_function or [])
compiler = args.compiler.resolve(strict=True)
fixtures = runpy.run_path(str(args.fixtures.resolve(strict=True)), run_name="blot_lease_fixture")
expected = fixtures["EXPECTED"]
options = [str(compiler), str(args.entry.resolve()), "--stdlib", str(args.stdlib.resolve()),
           "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
           "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0", "--jobs", str(args.jobs)]
def cpu_pressure_total_us():
    with Path("/proc/pressure/cpu").open() as f:
        return int(next(field.split("=", 1)[1] for field in f.readline().split() if field.startswith("total=")))


saved_env = {k: v for k, v in os.environ.items() if not k.startswith("GOOSE_")}
modes = ([("ordinary", None)] if not args.without_baseline else []) + [
    (mode, call) for call in args.launch
    for mode in (("direct", "direct-split") if args.compare_split else ("direct",))
]
if args.cuts:
    modes.append(("cuts", None))
if args.clock:
    modes.append(("clock", None))
assert modes
marker_prefixes = (b"LIVE_", b"PEER_", b"DELTA_", b"NATIVE_", b"LOOK_", b"CYCLE_")
rows = []
with tempfile.TemporaryDirectory(prefix="goose-direct-build-") as directory, \
     gzip.open(args.out.with_suffix(".log.gz"), "wb") as raw:
    output = Path(directory)/"blot.wasm"
    for r in range(args.rounds):
        shift = r % len(modes)
        for mode, launch in modes[shift:] + modes[:shift]:
            env = saved_env.copy()
            if mode != "ordinary":
                env["GOOSE_DELTA_CALLS"] = "0"
            if mode == "cuts":
                env["GOOSE_NATIVE_DIRECT_CUTS"] = "1"
            if mode == "clock":
                env["GOOSE_NATIVE_BUILD_CLOCK"] = "1"
            if mode.startswith("direct"):
                env.update(GOOSE_NATIVE_DIRECT_BUILD=str(launch), GOOSE_NATIVE_BUILD_DESCENDANT="1",
                           GOOSE_NATIVE_BUILD_SHARE="1", GOOSE_DELTA_SHARE_TAILS="1",
                           GOOSE_NATIVE_ALLOC_TRIM_WORK="both")
                if args.split or mode == "direct-split":
                    env["GOOSE_NATIVE_ALLOC_SPLIT_WORKER_PAGES"] = "1"
                if args.no_audit:
                    env["GOOSE_NATIVE_ALLOC_TIMING_NO_AUDIT"] = "1"
                if not args.no_peers:
                    env.update(GOOSE_NATIVE_EMITTER_PEER="1",
                               GOOSE_LEASE_EXCHANGE="ready:194799,1134708,1162775,1376974",
                               GOOSE_NATIVE_INHERITED_RECEIPT="1", GOOSE_NATIVE_EXTRA_INHERITED="1",
                               GOOSE_NATIVE_RETURN_ROOT_RECEIPT="1",
                               GOOSE_NATIVE_ALLOC_PEER_WAIT_US=str(args.peer_wait_us))
                if args.peer_function:
                    functions = {110362, 662868, 680443, 812117, *args.peer_function}
                    env["GOOSE_NATIVE_DIRECT_FUNCTIONS"] = "1"
                    env["GOOSE_LEASE_EXCHANGE"] = "ready:" + ",".join(map(str, sorted(functions)))
                if args.peer_return_roots is not None:
                    env["GOOSE_NATIVE_DIRECT_RETURN_ROOTS"] = str(args.peer_return_roots)
                if args.inherited:
                    env["GOOSE_NATIVE_DIRECT_INHERITED"] = ",".join(map(str, args.inherited))
                if args.late_receipts:
                    env["GOOSE_NATIVE_LATE_RECEIPTS"] = "1"
                if args.trace_cycles:
                    env["GOOSE_BUILD_TRACE_CYCLES"] = "1"
                if args.trace_frames:
                    env["GOOSE_NATIVE_BUILD_FRAMES"] = "1"
                if args.inspect_appends:
                    env["GOOSE_NATIVE_BUILD_COMPARE_APPENDS"] = "1"
                if args.project:
                    env.update(GOOSE_NATIVE_DIRECT_PLAN="1", GOOSE_NATIVE_OWNERSHIP="1",
                               GOOSE_NATIVE_BUILD_OWNERSHIP="1", GOOSE_NATIVE_BUILD_COMPARE_APPENDS="1",
                               GOOSE_NATIVE_ALLOC_REUSE="1", GOOSE_NATIVE_ALLOC_REUSE_REFERENCES="1",
                               GOOSE_NATIVE_ALLOC_REUSE_SCOPES="1", GOOSE_NATIVE_ALLOC_INDEXED_ROWS="1",
                               GOOSE_NATIVE_ALLOC_INTERN_ROWS="1", GOOSE_NATIVE_ALLOC_PROJECT_ROWS="1",
                               GOOSE_NATIVE_ALLOC_PROJECT_PREFIX="1", GOOSE_NATIVE_ALLOC_PROJECT_PREFIX_FIELDS="1",
                               GOOSE_NATIVE_ALLOC_SCOPE_NAMESPACE="1", GOOSE_NATIVE_ALLOC_PROJECT_TEXT="1",
                               GOOSE_NATIVE_ALLOC_ALL_DOMAINS="1", GOOSE_NATIVE_ALLOC_RETAIN_NODE_BASE="1",
                               GOOSE_NATIVE_ALLOC_PREPARE_PRIORS="1")
                    if args.try_plan:
                        env["GOOSE_NATIVE_DIRECT_TRY_PLAN"] = "1"
                    if args.jobs > 1:
                        env["GOOSE_NATIVE_ALLOC_PARALLEL_STAGE"] = "1"
                    if not args.allow_rejected:
                        env["GOOSE_NATIVE_ALLOC_REQUIRE_PEERS"] = "1"
            output.unlink(missing_ok=True)
            run_args = options + (["--dump-ir"] if args.ir else ["-o", str(output)])
            pressure = cpu_pressure_total_us()
            start = time.perf_counter_ns()
            p = subprocess.run(run_args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
            wall = time.perf_counter_ns() - start
            pressure = cpu_pressure_total_us() - pressure
            raw.write(f"RUN {r} {mode} {launch}\n".encode() + p.stderr + b"\n")
            trace, diagnostics = [], []
            for line in p.stderr.splitlines(keepends=True):
                if line.startswith(marker_prefixes):
                    trace.append(line.decode().strip())
                else:
                    diagnostics.append(line)
            digest = hashlib.sha256(p.stdout if args.ir else output.read_bytes() if output.is_file() else b"").hexdigest()
            warnings = hashlib.sha256(b"".join(diagnostics)).hexdigest()
            result = dict(mode=mode, round=r, call=launch, wall_ns=wall, returncode=p.returncode,
                          warnings=warnings, output=digest, trace=trace, cpu_pressure_us=pressure)
            has = lambda prefix: any(line.startswith(prefix+" ") for line in trace)
            ok = p.returncode == 0 and digest == expected["ir" if args.ir else "wasm"] and warnings == expected["warnings"]
            if mode.startswith("direct"):
                ok = ok and has("LIVE_BUILD_DIRECT_LAUNCH") and has("LIVE_BUILD_DIRECT_WINDOW")
            elif mode == "cuts":
                ok = ok and has("LIVE_BUILD_DIRECT_DEMAND")
            result["success"] = ok
            rows.append(result)
            marks = [line for line in trace if line.startswith(("LIVE_BUILD_DIRECT_WINDOW ", "LIVE_BUILD_ALLOC_TIME "))]
            print(mode, launch, r, f"{wall/1e6:.1f}", ok, marks, flush=True)
args.out.write_text(json.dumps(dict(compiler=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                                   options=options, affinity=sorted(os.sched_getaffinity(0)), rows=rows),indent=2)+"\n")
if not all(row["success"] for row in rows):
    raise SystemExit(1)
