"""Measure full self-compiles in new processes on the frozen source tree."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

from prepare import ARGS, D, EXPECTED, REV, WORK

HOST = D / "host/wtime-aot/target/release/goose-wtime-aot"


def trial(name, jobs, cold=False, full=False):
    output = D / "rebuilt.wasm"
    output.unlink(missing_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    env.pop("GOOSE_BENCH_FULL_COPY", None)
    if full:
        env["GOOSE_BENCH_FULL_COPY"] = "1"
    cmd = [HOST, D / f"{name}.wasm", "--memory-limit-mib", "262144",
           "--timing-json", D / "time.json"]
    if not cold:
        cmd.extend(["--cache", D / f"{name}.cache"])
    cmd.extend(["--", "selfhost/main.goose", *ARGS, "--jobs", str(jobs),
                "--wasm-stats", D / "stats.json", "-o", output])
    start = time.perf_counter()
    with (D / "log").open("w") as log, subprocess.Popen(
            cmd, env=env, stdin=subprocess.DEVNULL, stderr=log) as proc:
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
    wall = time.perf_counter() - start
    trace = (D / "log").read_text()
    if proc.returncode or output.read_bytes() != (D / "base.wasm").read_bytes():
        raise RuntimeError(f"Failed self-compile {cmd}\n{trace}")
    t = json.loads((D / "time.json").read_text())
    stats = json.loads((D / "stats.json").read_text())
    result = dict(wall_ms=round(wall * 1000, 2), cpu_ms=round((usage.ru_utime + usage.ru_stime) * 1000, 2),
                  peak_kib=usage.ru_maxrss, emit_ms=round(stats["backend_ns"] / 1e6, 2),
                  guest_ms=round(t["run_ns"] / 1e6, 2), engine_ms=round(t["compile_ns"] / 1e6, 2))
    if name != "base" and jobs > 1:
        copies = [int(x) for x in re.findall(r"copied (\d+)", trace)]
        if len(copies) != jobs:
            raise RuntimeError(f"Missing workers\n{trace}")
        result.update(input_bytes=int(re.search(r"input (\d+)", trace)[1]),
                      output_bytes=sum(map(int, re.findall(r"done \d+ bytes (\d+)", trace))),
                      copied_ms=max(copies), merged_ms=int(re.search(r"merged (\d+)", trace)[1]))
    print(name, jobs, result["wall_ms"], result["emit_ms"], result["peak_kib"], flush=True)
    return result


def main():
    os.chdir(WORK)
    report = dict(revision=REV, sha256=EXPECTED, load_start=os.getloadavg(), controls={}, pairs=[])
    for name in EXPECTED:
        trial(name, 4)
    for i in range(6):
        for cold in (False, True) if i % 2 == 0 else (True, False):
            names = ("base", "parallel") if i % 2 == 0 else ("parallel", "base")
            row = {name: trial(name, 4, cold) for name in names}
            report["pairs"].append({"cold": cold, **row})
            Path("results.json").write_text(json.dumps(report, indent=2) + "\n")

    # Retain setup costs and other worker counts separately from the paired runs.
    modes = {"serial": ("parallel", 1), "push": ("slow", 4, False, True),
             "full_copy": ("parallel", 4, False, True), "two": ("parallel", 2),
             "four": ("parallel", 4), "six": ("parallel", 6), "eight": ("parallel", 8)}
    for i in range(3):
        for key in list(modes)[::1 if i != 1 else -1]:
            report["controls"].setdefault(key, []).append(trial(*modes[key]))
    report["load_end"] = os.getloadavg()
    Path("results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
