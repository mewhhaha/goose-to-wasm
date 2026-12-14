"""Measure unchanged and opt-in programs on regular wtime-aot hosts on Linux x64."""

import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1] / "2026-12-12/stage-speed"))
from measure import busy, digest, instructions


def quiet():
    def pressure():
        return int(Path("/proc/pressure/cpu").read_text().splitlines()[0].split("total=")[1]) / 1e6

    deadline = time.monotonic() + 180
    while True:
        t, start, stalled = time.monotonic(), busy(), pressure()
        time.sleep(0.35)
        dt = time.monotonic() - t
        load = (busy() - start) / dt
        if load <= 3.5 and (pressure() - stalled) / dt <= 0.05:
            return load
        if time.monotonic() > deadline:
            raise TimeoutError("System occupied")


def trial(host, module, case, work, expected):
    timing = work / "run.json"
    timing.unlink(missing_ok=True)
    command = [host, "--threads", "8", "--memory-limit-mib", "65536",
               "--timing-json", timing, module, "--"]
    if case == "large":
        command.append("large")
    with (work / "output").open("wb") as stream:
        fd = instructions()
        start = time.monotonic()
        try:
            with subprocess.Popen(command, stdout=stream, stdin=subprocess.DEVNULL) as child:
                _, status, usage = os.wait4(child.pid, 0)
                child.returncode = os.waitstatus_to_exitcode(status)
            wall = time.monotonic() - start
            count, = struct.unpack("Q", os.read(fd, 8))
        finally:
            os.close(fd)
    result = (work / "output").read_bytes()
    if case == "mandelbrot":
        result = result.splitlines()[0]
    if child.returncode or result != expected:
        raise ValueError(f"{case} failed with code {child.returncode}: {result[:100]!r}")
    timers = json.loads(timing.read_text())
    return dict(cpu=usage.ru_utime + usage.ru_stime, wall=wall, instructions=count,
                rss_kib=usage.ru_maxrss, run_ns=timers["run_ns"], compile_ns=timers["compile_ns"])


def measure(args, work):
    # The runner has the standard clock import, but lacks langbench's stdin adapter.
    src = (ROOT / "bench/langbench/mandelbrot.goose").read_text()
    src = src.replace("extern fn bench_input() -> i64;\n", "")
    for value in (768, 512, 1):
        src = src.replace("bench_input()", str(value), 1)
    mandel = work / "mandelbrot.goose"
    mandel.write_text(src)
    srcs = dict(mandelbrot=mandel, sorting=ROOT / "examples/sorting.goose", transfer=HERE / "transfer.goose")
    programs = {}
    report = dict(rounds=args.rounds, tools={k: digest(getattr(args, k)) for k in
                  ("old_host", "new_host", "before", "after")}, sources={k: digest(v) for k, v in srcs.items()},
                  modules={}, runs=[])
    for name, source in srcs.items():
        for variant in ["before", "after"] + (["separate"] if name == "transfer" else []):
            target = work / f"{name}-{variant}.wasm"
            extra = ["--wasm-worker-arrays"] if variant == "separate" else []
            compiler = args.before if variant == "before" else args.after
            subprocess.run([compiler, source, "--stdlib", "stdlib", "--wasm-memory64",
                            "--wasm-max-pages", "1048576", "-O2", *extra, "-o", target],
                           cwd=ROOT, check=True)
            data = target.read_bytes()
            if (b"thread_spawnv" in data) != (variant == "separate"):
                raise ValueError(f"Unexpected imports in {target}")
            if variant == "after" and programs[name, "before"].read_bytes() != data:
                raise ValueError(f"{name} changed with default options")
            programs[name, variant] = target
            report["modules"][target.name] = digest(target)
    expected = dict(small=b"17200\n", large=b"1056964132\n",
                    mandelbrot=b"76415572", sorting=(ROOT / "examples/expected/sorting.out").read_bytes())
    for i in range(args.rounds):
        for case, result in expected.items():
            if args.case and case != args.case:
                continue
            program = case if case in srcs else "transfer"
            modes = ["before", "after"] + (["separate"] if program == "transfer" else [])
            j = i // 2 % len(modes)
            order = modes[j:] + modes[:j]
            load = quiet()
            for variant in (order[::-1] if i % 2 else order):
                host = args.old_host if variant == "before" else args.new_host
                row = trial(host, programs[program, variant], case, work, result)
                report["runs"].append(dict(round=i + 1, case=case, mode=variant,
                                           pre_group_cpus=load, **row))
            print(i + 1, case, flush=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ["before", "after", "old_host", "new_host", "output"]:
        parser.add_argument(key, type=Path)
    parser.add_argument("--rounds", default=24, type=int)
    parser.add_argument("--case", choices=["small", "large", "sorting", "mandelbrot"])
    with tempfile.TemporaryDirectory() as tmp:
        measure(parser.parse_args(), Path(tmp))
