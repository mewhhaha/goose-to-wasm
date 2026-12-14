"""Measure translation and execution separately for both address widths."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[4]
compiler, regular, quick, output = (Path(s).resolve() for s in sys.argv[1:])


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


report = dict(
    compiler=digest(compiler),
    regular=digest(regular),
    quick=digest(quick),
    modules={},
    runs=[],
)
os.environ["GOOSEW_DAEMON"] = "0"
with tempfile.TemporaryDirectory() as work:
    wasm = Path(work) / "test.wasm"
    timing = Path(work) / "time.json"
    for name in ("sorting", "life", "sudoku", "sieve", "maze", "squares", "tour", "vm"):
        expected = (root / "examples" / "expected" / (name + ".out")).read_bytes()
        for width in (32, 64):
            flags = ["--wasm-memory64"] if width == 64 else []
            subprocess.run(
                [
                    compiler,
                    f"examples/{name}.goose",
                    "--stdlib",
                    "stdlib",
                    "-O2",
                    *flags,
                    "-o",
                    wasm,
                ],
                cwd=root,
                check=True,
            )
            case = f"{name}-{width}"
            report["modules"][case] = digest(wasm)
            for i in range(6):
                hosts = [("regular", regular), ("quick", quick)]
                for mode, host in hosts[::-1] if i % 2 else hosts:
                    timing.unlink(missing_ok=True)
                    start = time.monotonic_ns()
                    result = subprocess.run(
                        [host, "--timing-json", timing, wasm],
                        capture_output=True,
                        check=True,
                    )
                    elapsed = time.monotonic_ns() - start
                    if result.stdout != expected:
                        raise ValueError(case, mode, result.stderr)
                    d = json.loads(timing.read_text())
                    report["runs"].append(
                        dict(
                            case=case,
                            round=i + 1,
                            mode=mode,
                            wall_ns=elapsed,
                            compile_ns=d["compile_ns"],
                            run_ns=d["run_ns"],
                        )
                    )
            output.write_text(json.dumps(report, indent=2) + "\n")
