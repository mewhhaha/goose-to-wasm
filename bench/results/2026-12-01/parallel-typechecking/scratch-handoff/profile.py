#!/usr/bin/env python3
"""Check the ordinary launch window and attribute isolated lease sampling."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("compiler", type=Path)
parser.add_argument("entry", type=Path)
parser.add_argument("stdlib", type=Path)
parser.add_argument("measure", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
compiler = args.compiler.resolve(strict=True)
expected = runpy.run_path(str(args.measure.resolve(strict=True)), run_name="blot_lease_fixture")["EXPECTED"]
options = [str(compiler), str(args.entry.resolve()), "--stdlib", str(args.stdlib.resolve()),
           "--target", "wasm-direct", "--wasm-memory64", "--wasm-max-pages", "65536",
           "--library", "--reachable-program", "--expansion-node-limit", "1000000", "-O0", "--jobs", "8"]
base = {k: v for k, v in os.environ.items() if not k.startswith("GOOSE_")}
rows = []
with tempfile.TemporaryDirectory(prefix="goose-lease-profile-") as directory:
    module = Path(directory) / "blot.wasm"
    for mode in ("clock-0", "clock-1", "clock-2", "scan-isolated"):
        env = dict(base, GOOSE_NATIVE_BUILD_CLOCK="1", GOOSE_DELTA_CALLS="0")
        if mode == "scan-isolated":
            env.update(GOOSE_DELTA_CALLS="1038519", GOOSE_DELTA_COMPARE_PAGES="1",
                       GOOSE_DELTA_SHARE_TAILS="1", GOOSE_DELTA_PROFILE_TABLES="1",
                       GOOSE_NATIVE_ALLOC_TRIM_WORK="both")
        module.unlink(missing_ok=True)
        run = subprocess.run(options+["-o", str(module)], env=env, capture_output=True, timeout=300)
        (args.output.parent/(mode+".log")).write_bytes(run.stderr)
        output = hashlib.sha256(module.read_bytes()).hexdigest() if module.is_file() else ""
        trace, diagnostics = [], []
        for line in run.stderr.splitlines(keepends=True):
            if line.startswith((b"LIVE_", b"DELTA_")):
                trace.append(line.decode().strip())
            else:
                diagnostics.append(line)
        warning_hash = hashlib.sha256(b"".join(diagnostics)).hexdigest()
        marks = [line for line in trace if line.startswith("LIVE_BUILD_CLOCK ")]
        applied = [line for line in trace if line.startswith("DELTA_APPLIED 1038519 1034809 ")]
        ok = (run.returncode == 0 and not run.stdout and output == expected["wasm"] and
              warning_hash == expected["warnings"] and len(applied) == int(mode == "scan-isolated"))
        rows.append(dict(mode=mode, output=output, warnings=warning_hash, returncode=run.returncode,
                         success=ok, events=trace))
        print(mode, ok, marks, flush=True)
args.output.write_text(json.dumps(dict(compiler=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                                      options=options, rows=rows), indent=2) + "\n")
if not all(row["success"] for row in rows):
    raise SystemExit(1)
