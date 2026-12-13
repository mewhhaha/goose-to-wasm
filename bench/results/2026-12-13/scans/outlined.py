"""Time two compilers’ outlined Wasm64 on the same wtime-aot core."""

import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "effects"
REFERENCE = HERE.parents[1] / "2026-12-12" / "shrink-checks"
sys.path.insert(0, str(REFERENCE))
from sorting import sample

from engine import CASES, ROOT, digest


def run(before, after, runner, dest, rounds, repeat=1, names=None):
    cpus = os.sched_getaffinity(0)
    tools = {"before": before, "after": after, "runner": runner}
    report = {"tools": {k: digest(v) for k, v in tools.items()}, "cases": {}}
    expected = json.loads((REFERENCE / "runtime.json").read_text())["cases"]
    os.environ["GOOSEW_DAEMON"] = "0"
    with tempfile.TemporaryDirectory() as work:
        if not names:
            names = ["sudoku", "life"] if repeat > 1 else [*CASES, "push", "bytes"]
        for name in names:
            fractal = name == "mandelbrot"
            src = Path("bench/langbench" if fractal else "examples") / f"{name}.goose"
            if name == "push":
                src = (HERE.parent / "regions/push.goose").relative_to(ROOT)
                wanted = hashlib.sha256(f"{sum(range(3000000))}\n".encode()).hexdigest()
            elif name == "bytes":
                src = (HERE / "bytes.goose").relative_to(ROOT)
                total = 4 * sum(i % 256 for i in range(750000))
                wanted = hashlib.sha256(f"{total}\n".encode()).hexdigest()
            else:
                wanted = expected[name]["result"]
                if digest(ROOT / src) != expected[name]["source"]:
                    raise ValueError(f"{name} source changed")
            if repeat > 1 and not fractal:
                program = (
                    (ROOT / src).read_text().replace("fn main()", "fn run_example()")
                )
                if name == "maze":
                    program = program.replace(
                        "fn run_example() {",
                        "fn run_example() { grid.clear(); W = 0; H = 0;",
                    )
                program += f"\nfn main() {{ for n in {repeat} {{ run_example(); }} }}\n"
                src = Path(work) / f"{name}.goose"
                src.write_text(program)
                report["invocations_per_run"] = repeat
            for bits in (64,):
                row = {"source": digest(ROOT / src), "result": wanted, "runs": []}
                report["cases"][f"{name}-{bits}"] = row
                flags = ["--wasm-memory64"] if bits == 64 else []
                paths = {}
                for tag, tool in (("before", before), ("after", after)):
                    out = paths[tag] = Path(work) / f"{tag}.wasm"
                    subprocess.run(
                        [
                            tool,
                            src,
                            "--stdlib",
                            "stdlib",
                            "-O2",
                            "--wasm-outline",
                            "--wasm-max-pages",
                            "4096",
                            *flags,
                            "-o",
                            out,
                        ],
                        cwd=ROOT,
                        check=True,
                    )
                    row[tag] = digest(out)
                changed = row["before"] != row["after"]
                count = rounds if changed else 1
                timing = Path(work) / "timing.json"
                for i in range(count):
                    first = sample()
                    time.sleep(0.04)
                    last = sample()
                    cpu = min(
                        cpus, key=lambda x: (last[x] - first[x], (x - i) % len(last))
                    )
                    os.sched_setaffinity(0, {cpu})
                    try:
                        for tag in reversed(paths) if i % 2 else paths:
                            timing.unlink(missing_ok=True)
                            machine = Path(work) / "native.bin"
                            machine.unlink(missing_ok=True)
                            output = subprocess.check_output(
                                [runner, "--timing-json", timing, paths[tag]],
                                cwd=work,
                                env=dict(os.environ, WTIME_MACHINE=str(machine)),
                                input=b"2048 1000 1\n" if fractal else b"",
                            )
                            output = output.splitlines()[0] if fractal else output
                            part, rest = divmod(len(output), repeat)
                            if (
                                rest
                                or output != output[:part] * repeat
                                or hashlib.sha256(output[:part]).hexdigest() != wanted
                            ):
                                raise ValueError(f"{tag} changed {name} result")
                            v = json.loads(timing.read_text())
                            key = tag + "_x64"
                            code = digest(machine)
                            if row.setdefault(key, code) != code:
                                raise ValueError(f"{name} produced different code for {tag}")
                            row["runs"].append(
                                {
                                    "compiler": tag,
                                    "pair": i + 1,
                                    "cpu": cpu,
                                    "wall_ns": v["run_ns"],
                                    "cpu_ns": v["cpu_ns"],
                                    "instructions": v["retired"],
                                }
                            )
                    finally:
                        os.sched_setaffinity(0, cpus)
                print(
                    name,
                    bits,
                    count,
                    *(
                        statistics.median(
                            r["cpu_ns"] for r in row["runs"] if r["compiler"] == k
                        )
                        for k in paths
                    ),
                    flush=True,
                )
                dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    run(
        *(Path(x).resolve() for x in sys.argv[1:5]),
        *map(int, sys.argv[5:7]),
        names=sys.argv[7:],
    )
