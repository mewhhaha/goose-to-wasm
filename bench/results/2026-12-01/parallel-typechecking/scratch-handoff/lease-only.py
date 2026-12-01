#!/usr/bin/env python3
"""Measure the isolated Blot2 body lease without the earlier workers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("compiler", type=Path)
parser.add_argument("entry", type=Path)
parser.add_argument("stdlib", type=Path)
parser.add_argument("measure", type=Path, help="frozen workload fixtures")
parser.add_argument("output", type=Path)
parser.add_argument("--rounds", default=9, type=int)
parser.add_argument("--compare-split", action="store_true")
args = parser.parse_args()
args.compiler = args.compiler.resolve(strict=True)
utils = runpy.run_path(str(args.measure.resolve(strict=True)), run_name="blot_lease_fixture")
expected = utils["EXPECTED"]
digest = lambda data: hashlib.sha256(data).hexdigest()
options = [
    str(args.compiler), str(args.entry.resolve()), "--stdlib", str(args.stdlib.resolve()),
    "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
    "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0", "--jobs", "8",
]
modes = ("ordinary", "trimmed", "split") if args.compare_split else ("ordinary", "lease", "trimmed")
env = {k: v for k, v in os.environ.items() if not k.startswith("GOOSE_")}
rows = []
with tempfile.TemporaryDirectory(prefix="goose-lease-body-") as directory:
    module = Path(directory) / "blot.wasm"
    for round_index in range(args.rounds):
        shift = round_index % len(modes)
        for mode in modes[shift:] + modes[:shift]:
            settings = env.copy()
            if mode != "ordinary":
                settings.update(GOOSE_DELTA_CALLS="1038519", GOOSE_DELTA_COMPARE_PAGES="1",
                                GOOSE_DELTA_SHARE_TAILS="1")
            if mode in ("trimmed", "split"):
                settings["GOOSE_NATIVE_ALLOC_TRIM_WORK"] = "both"
            if mode == "split":
                settings["GOOSE_NATIVE_ALLOC_SPLIT_WORKER_PAGES"] = "1"
            module.unlink(missing_ok=True)
            start = time.perf_counter_ns()
            result = subprocess.run(options + ["-o", str(module)], env=settings,
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
            wall_ns = time.perf_counter_ns() - start
            warnings, events = [], []
            for line in result.stderr.splitlines(keepends=True):
                if line.startswith((b"DELTA_", b"LIVE_")):
                    events.append(line.decode().strip())
                else:
                    warnings.append(line)
            output = digest(module.read_bytes()) if module.is_file() else ""
            diagnostic = digest(b"".join(warnings))
            applied = [line for line in events if line.startswith("DELTA_APPLIED 1038519 1034809 ")]
            trimmed = [line for line in events if line.startswith("LIVE_BUILD_TRIM_WORK L ")]
            split = [line for line in events if line.startswith("LIVE_BUILD_SPLIT_MAPPINGS ")]
            ok = (result.returncode == 0 and not result.stdout and
                  output == expected["wasm"] and diagnostic == expected["warnings"] and
                  len(applied) == int(mode != "ordinary") and len(trimmed) == int(mode in ("trimmed", "split")) and
                  len(split) == int(mode == "split"))
            rows.append(dict(mode=mode, round=round_index, wall_ns=wall_ns, output=output,
                             warnings=diagnostic, returncode=result.returncode, events=events, success=ok))
            print(mode, round_index, f"{wall_ns / 1e6:.1f}", ok, flush=True)
args.output.write_text(json.dumps(dict(compiler=digest(args.compiler.read_bytes()), options=options,
                                      affinity=sorted(os.sched_getaffinity(0)), rows=rows), indent=2) + "\n")
if not all(row["success"] for row in rows):
    raise SystemExit(1)
