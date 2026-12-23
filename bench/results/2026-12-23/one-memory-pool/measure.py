#!/usr/bin/env python3
"""Compare two goosew builds on the examples: compile time, size and run time."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
EXAMPLES = "errors functions life maze sieve sorting squares sudoku tour vm".split()


def timed(command, count):
    """Milliseconds of each run, and the output that every run must share."""
    times, outputs = [], set()
    for _ in range(count):
        start = time.perf_counter()
        run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, cwd=ROOT)
        times.append((time.perf_counter() - start) * 1000)
        outputs.add((run.returncode, run.stdout))
    if len(outputs) != 1:
        raise SystemExit(f"output changed between runs: {command}")
    return times, outputs.pop()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--before", type=Path, required=True)
parser.add_argument("--after", type=Path, required=True)
parser.add_argument("--wtime-aot", type=Path, required=True)
parser.add_argument("--node", default="node")
parser.add_argument("--stdlib", type=Path, required=True, help="the library both compilers read")
parser.add_argument("--samples", type=int, default=15)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()

rows = []
with tempfile.TemporaryDirectory() as work:
    for name in EXAMPLES:
        row, answers = {"example": name}, set()
        built = {}
        for label, compiler in (("before", args.before), ("after", args.after)):
            wasm, exe = Path(work) / f"{name}-{label}.wasm", Path(work) / f"{name}-{label}"
            built[label] = (
                [compiler, ROOT / f"examples/{name}.goose", "--stdlib", args.stdlib, "-O2", "--no-daemon", "-o", wasm], wasm, exe)
            subprocess.run(built[label][0], check=True, stdin=subprocess.DEVNULL, capture_output=True)
            subprocess.run([args.wtime_aot, wasm, "-o", exe], check=True, capture_output=True)
            row[label] = {"wasm_bytes": wasm.stat().st_size, "aot_bytes": exe.stat().st_size,
                          "wasm_sha256": hashlib.sha256(wasm.read_bytes()).hexdigest(),
                          "compile_ms": [], "aot_run_ms": [], "v8_run_ms": []}
        # Alternate the compilers so that drift in the machine reaches both.
        for sample in range(args.samples):
            order = ("before", "after") if sample % 2 == 0 else ("after", "before")
            for label in order:
                command, wasm, exe = built[label]
                row[label]["compile_ms"] += timed(command, 1)[0]
                times, answer = timed([exe], 1)
                row[label]["aot_run_ms"] += times
                answers.add(answer)
                if sample < 7:
                    times, answer = timed([args.node, ROOT / "scripts/run_wasm.mjs", wasm], 1)
                    row[label]["v8_run_ms"] += times
                    answers.add(answer)
        if len(answers) != 1:
            raise SystemExit(f"{name}: outputs differ")
        rows.append(row)
        middle = {label: {key: round(statistics.median(row[label][key]), 2) for key in ("compile_ms", "aot_run_ms", "v8_run_ms")}
                  for label in built}
        print(f"| {name} | " + " | ".join(
            f"{row['before'][key]:,} → {row['after'][key]:,}" for key in ("wasm_bytes", "aot_bytes")) + " | " + " | ".join(
            f"{middle['before'][key]} → {middle['after'][key]}" for key in ("compile_ms", "aot_run_ms", "v8_run_ms")) + " |", flush=True)

args.output.write_text(json.dumps({
    "cpus": os.cpu_count(), "samples": args.samples,
    "sha256": {str(key): hashlib.sha256(Path(path).read_bytes()).hexdigest()
               for key, path in (("before", args.before), ("after", args.after), ("wtime_aot", args.wtime_aot))},
    "rows": rows}, indent=1) + "\n")
