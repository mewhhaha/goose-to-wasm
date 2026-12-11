"""Paired full builds on Linux. Run from the repository root, see README.md."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def measure(command, sources, output, reference, stats, timing):
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    timing.unlink(missing_ok=True)
    start = time.perf_counter()
    with subprocess.Popen(command, cwd=sources, stdin=subprocess.DEVNULL) as proc:
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
    wall = time.perf_counter() - start
    if proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, command)
    if output.read_bytes() != reference:
        raise ValueError(f"Different compiler output from {command}")
    result = dict(wall_s=wall, cpu_s=usage.ru_utime + usage.ru_stime, rss_kib=usage.ru_maxrss)
    if timing.exists():
        t = json.loads(timing.read_text())
        result.update(engine_compile_s=t["compile_ns"] / 1e9, guest_s=t["run_ns"] / 1e9)
    t = json.loads(stats.read_text())
    for name in ("parse", "typecheck", "lifetime", "optimize", "backend"):
        result[name + "_s"] = t[name + "_ns"] / 1e9
    result["typecheck_s"] -= result["lifetime_s"]
    return {k: round(v, 5) for k, v in result.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "candidate", "host", "work"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--grouped", action="store_true", help="repeat the earlier grouped trials")
    opt = parser.parse_args()
    base, candidate, host, work = (p.resolve() for p in (opt.base, opt.candidate, opt.host, opt.work))
    sources = work / "frozen"
    os.environ["GOOSEW_DAEMON"] = "0"
    args = ["selfhost/main.goose", "--stdlib", "stdlib", "--wasm-memory64",
            "--wasm-max-pages", "4194304", "-O2"]
    report = {"sha256": {}, "pairs": {}}
    output, stats, timing = (work / f"trial.{ext}" for ext in ("wasm", "stats", "timing"))
    compilers = {"base": base, "candidate": candidate}
    for name, compiler in compilers.items():
        module = work / f"{name}.wasm"
        subprocess.run([compiler, *args, "-o", module], check=True,
                       cwd=sources if name == "base" else Path.cwd())
        report["sha256"][name] = hashlib.sha256(module.read_bytes()).hexdigest()
    reference = (work / "base.wasm").read_bytes()

    def trial(mode, name):
        if mode.startswith("native"):
            cmd = [compilers[name], "--jobs", mode[-1]]
        else:
            cmd = [host, "--memory-limit-mib", "262144", work / f"{name}.wasm",
                   "--timing-json", timing]
            if mode == "warm":
                cmd.extend(["--cache", work / f"{name}.precompiled"])
            if mode == "fast":
                cmd.append("--fast")
            cmd.append("--")
        cmd.extend([*args, "--wasm-stats", stats, "-o", output])
        return measure(cmd, sources, output, reference, stats, timing)

    for name in compilers:
        trial("warm", name)
    modes = ("warm", "cold", "native1", "native8", "fast")
    if opt.grouped:
        schedule = [(i, mode) for mode, count in zip(modes, (8, 6, 6, 6, 4)) for i in range(count)]
    else:
        # Keep each mode close in time to its controls under fluctuating system load.
        schedule = [(i, mode) for i in range(6) for mode in modes[i:] + modes[:i]]
    for i, mode in schedule:
        order = reversed(compilers) if i % 2 else compilers
        row = {name: trial(mode, name) for name in order}
        report["pairs"].setdefault(mode, []).append(row)
        print(mode, i, *(row[k]["wall_s"] for k in compilers), flush=True)
        (work / "results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
