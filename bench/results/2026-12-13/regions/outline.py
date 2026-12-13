"""Measure runtime of outlined Wasm on one CPU per alternating pair."""

import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[1] / "2026-12-12" / "shrink-checks"
sys.path.insert(0, str(REFERENCE))
from engine import CASES, ROOT, digest
from sorting import sample


def run(before, after, host, dest, rounds):
    cpus = os.sched_getaffinity(0)
    tools = {"before": before, "after": after, "engine": host}
    report = {"tools": {k: digest(v) for k, v in tools.items()}, "cases": {}}
    expected = json.loads((REFERENCE / "runtime.json").read_text())["cases"]
    os.environ["GOOSEW_DAEMON"] = "0"
    with tempfile.TemporaryDirectory() as work:
        for name in [*CASES, "push"]:
            fractal = name == "mandelbrot"
            src = Path("bench/langbench" if fractal else "examples") / f"{name}.goose"
            if name == "push":
                src = (HERE / "push.goose").relative_to(ROOT)
                wanted = hashlib.sha256(f"{sum(range(3000000))}\n".encode()).hexdigest()
            else:
                wanted = expected[name]["result"]
                if digest(ROOT / src) != expected[name]["source"]:
                    raise ValueError(f"{name} source changed")
            for bits in (32, 64):
                row = {"source": digest(ROOT / src), "result": wanted, "runs": []}
                report["cases"][f"{name}-{bits}"] = row
                flags = ["--wasm-memory64"] if bits == 64 else []
                paths = {}
                for tag, tool in (("before", before), ("after", after)):
                    out = paths[tag] = Path(work) / f"{tag}.wasm"
                    subprocess.run([tool, src, "--stdlib", "stdlib", "-O2", "--wasm-outline",
                                    "--wasm-max-pages", "4096", *flags, "-o", out],
                                   cwd=ROOT, check=True)
                    row[tag] = digest(out)
                count = 1 if row["before"] == row["after"] else rounds
                timing = Path(work) / "timing.json"
                for i in range(count):
                    first = sample()
                    time.sleep(.04)
                    last = sample()
                    cpu = min(cpus, key=lambda x: (last[x] - first[x], (x - i) % len(last)))
                    os.sched_setaffinity(0, {cpu})
                    try:
                        for tag in reversed(paths) if i % 2 else paths:
                            timing.unlink(missing_ok=True)
                            output = subprocess.check_output(
                                [host, "--timing-json", timing, paths[tag]], cwd=work,
                                input=b"2048 1000 1\n" if fractal else b"")
                            output = output.splitlines()[0] if fractal else output
                            if hashlib.sha256(output).hexdigest() != wanted:
                                raise ValueError(f"{tag} changed {name} result")
                            v = json.loads(timing.read_text())
                            row["runs"].append(dict(compiler=tag, pair=i+1, cpu=cpu,
                                                    wall_ns=v["run_ns"], cpu_ns=v["cpu_ns"],
                                                    instructions=v["retired"]))
                    finally:
                        os.sched_setaffinity(0, cpus)
                print(name, bits, count, *(statistics.median(r["cpu_ns"] for r in row["runs"]
                                                            if r["compiler"] == k)
                                           for k in paths), flush=True)
                dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:5]), int(sys.argv[5]))
