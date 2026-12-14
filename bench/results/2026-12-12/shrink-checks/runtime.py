"""Require the same delivery artifacts from both compilers on the runtime suite."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
CASES = ["squares", "sieve", "sudoku", "vm", "life", "tour", "maze", "sorting", "mandelbrot"]


def verify(before, after, aot, dest):
    os.environ["GOOSEW_DAEMON"] = "0"
    report = {"tools": {name: sha256(path.read_bytes()).hexdigest() for name, path in
                        [("before", before), ("after", after), ("wtime-aot", aot)]}, "cases": {}}
    with tempfile.TemporaryDirectory() as work:
        for name in CASES:
            mandelbrot = name == "mandelbrot"
            src = Path("bench/langbench" if mandelbrot else "examples") / f"{name}.goose"
            row = {"source": sha256((ROOT / src).read_bytes()).hexdigest()}
            for i, compiler in enumerate((before, after)):
                for key, flags in [("c", ["--target", "c"]), ("wasm64", ["--wasm-memory64"]),
                                   ("wasm32", [])]:
                    out = Path(work) / ("program.c" if key == "c" else "program.wasm")
                    out.unlink(missing_ok=True)
                    subprocess.run([compiler, src, "--stdlib", "stdlib", "-O2", *flags, "-o", out],
                                   cwd=ROOT, check=True)
                    digest = sha256(out.read_bytes()).hexdigest()
                    if i and digest != row[key]:
                        raise ValueError(f"{name} changed {key} output")
                    row[key] = digest
                exe = Path(work) / "program"
                exe.unlink(missing_ok=True)
                subprocess.run([aot, out, "--backend", "x64", "-o", exe], cwd=ROOT, check=True)
                digest = sha256(exe.read_bytes()).hexdigest()
                if i and digest != row["x64"]:
                    raise ValueError(f"{name} changed x64 output")
                row["x64"] = digest
            result = subprocess.run([exe], input=b"2048 1000 1\n" if mandelbrot else b"",
                                    stdout=subprocess.PIPE, check=True, cwd=ROOT).stdout
            if mandelbrot:
                result = result.splitlines()[0]
                expected = b"1038538536"
            else:
                expected = (ROOT / "examples/expected" / f"{name}.out").read_bytes()
            if result != expected:
                raise ValueError(f"Unexpected {name} output")
            row["result"] = sha256(result).hexdigest()
            report["cases"][name] = row
            print(name, "ok", flush=True)
    dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    verify(*(Path(x).resolve() for x in sys.argv[1:]))
