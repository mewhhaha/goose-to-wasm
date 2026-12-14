"""Measure guest execution separately, checking program results after every trial."""

import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

from runtime import ROOT, CASES


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(compiler, before, after, dest, rounds, examples_only):
    os.environ["GOOSEW_DAEMON"] = "0"
    tools = dict(compiler=compiler, before=before, after=after)
    report = {"sha256": {k: digest(v) for k, v in tools.items()}, "runs": []}
    fingerprints = json.loads(Path(__file__).with_name("runtime.json").read_text())["cases"]
    hosts = [("before", before), ("after", after)]
    with tempfile.TemporaryDirectory() as work:
        for name in CASES:
            mandelbrot = name == "mandelbrot"
            if mandelbrot and examples_only:
                continue
            src = Path("bench/langbench" if mandelbrot else "examples") / f"{name}.goose"
            out = Path(work) / f"{name}.wasm"
            subprocess.run([compiler, src, "--stdlib", "stdlib", "-O2", "-o", out],
                           cwd=ROOT, check=True)
            if digest(out) != fingerprints[name]["wasm32"]:
                raise ValueError(f"{name} input changed")
            times = {key: [] for key, _ in hosts}
            for i in range(rounds):
                for key, host in hosts[::-1] if i % 2 else hosts:
                    timing = Path(work) / "timing.json"
                    timing.unlink(missing_ok=True)
                    cmd = [host, "--timing-json", timing, out]
                    proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE,
                                          cwd=work, input=b"2048 1000 1\n" if mandelbrot else b"")
                    result = proc.stdout.splitlines()[0] if mandelbrot else proc.stdout
                    if hashlib.sha256(result).hexdigest() != fingerprints[name]["result"]:
                        raise ValueError(f"{key} changed {name} result")
                    run = json.loads(timing.read_text())
                    ns = run["run_ns"]
                    times[key].append(ns)
                    row = dict(name=name, host=key, round=i+1, run_ns=ns)
                    if "cpu_ns" in run:
                        row.update(cpu_ns=run["cpu_ns"], retired=run["retired"])
                    report["runs"].append(row)
            print(name, *(round(statistics.median(t) / 1e6, 4) for t in times.values()), flush=True)
            dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    measure(*(Path(x).resolve() for x in sys.argv[1:5]), int(sys.argv[5]), "--examples" in sys.argv[6:])
