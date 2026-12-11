"""One checked full build per process. All engine compilation is timed."""
from guest import ARGS, WORK
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import time

EXE = Path("host/wtime-aot/target/release/goose-wtime-aot")
RUNNERS = {"stock": WORK / "frozen" / EXE, "copy": WORK / "copy" / EXE, "mapped": WORK / "opt" / EXE}
CASES = {
    "stock": ("stock", "base", 1),
    "copy4": ("copy", "bodies", 4),
    "map4": ("mapped", "bodies", 4),
    "waves4": ("mapped", "waves", 4),
    "map8": ("mapped", "bodies", 8),
    "waves8": ("mapped", "waves", 8),
    "lean8": ("mapped", "bodies", 8),
}


def trial(case, reference):
    mode, module, jobs = CASES[case]
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for option in ("GOOSE_BENCH_FULL_COPY", "BENCH_LEAN_LOOPS", "WTIME_AOT_TIMINGS"):
        env.pop(option, None)
    if case == "lean8":
        env["BENCH_LEAN_LOOPS"] = "1"
    files = [WORK / ("trial." + ext) for ext in ("wasm", "timing", "stats", "log")]
    output, timing, stats, log = files
    for path in files:
        path.unlink(missing_ok=True)
    cmd = [RUNNERS[mode], "--memory-limit-mib", "262144", WORK / (module + ".wasm"),
           "--timing-json", timing, "--", *ARGS, "--jobs", str(jobs), "--wasm-stats", stats, "-o", output]
    start = time.perf_counter()
    with log.open("wb") as stream, subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stderr=stream,
                                                     cwd=WORK / "frozen", env=env) as proc:
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
    wall = time.perf_counter() - start
    trace = log.read_text()
    if proc.returncode or output.read_bytes() != reference:
        raise RuntimeError(f"Failed {case} or different bytes\n{trace}")
    t = json.loads(timing.read_text())
    s = json.loads(stats.read_text())
    result = dict(wall=wall, cpu=usage.ru_utime + usage.ru_stime, system=usage.ru_stime,
                  rss_kib=usage.ru_maxrss, engine=t["compile_ns"]/1e9, guest=t["run_ns"]/1e9)
    for k in ("parse", "typecheck", "lifetime", "optimize", "backend"):
        result[k] = s[k + "_ns"]/1e9
    result["typecheck"] -= result["lifetime"]
    result = {k: round(v, 6) for k, v in result.items()}
    if mode == "mapped":
        calls = re.findall(r"(\w+)_batch jobs (\d+) ready_us (\d+) wave_us (\d+) sent (\d+)", trace)
        if sum(k == "wasm" for k, *_ in calls) != 1 or any(int(n) != jobs for _, n, *_ in calls):
            raise RuntimeError(trace)
        if (module == "waves") != any(k == "val" for k, *_ in calls):
            raise RuntimeError(trace)
        result["waves"] = [dict(phase=k, jobs=int(n), ready_us=int(a), wall_us=int(b), sent=int(c))
                           for k, n, a, b, c in calls]
    if mode == "copy":
        copies = re.findall(r"copied (\d+)", trace)
        if len(copies) != jobs:
            raise RuntimeError(trace)
        result.update(ready_ms=max(map(int, copies)), input_bytes=int(re.search(r"input (\d+)", trace)[1]))
    print(case, result["wall"], result["engine"], result["lifetime"], result["backend"], flush=True)
    return result


if __name__ == "__main__":
    reference = (WORK / "base.wasm").read_bytes()
    report = {"hosts": {k: hashlib.sha256(path.read_bytes()).hexdigest() for k, path in RUNNERS.items()},
              "rounds": []}
    for i in range(6):
        order = list(CASES)
        j = i // 2 * 2
        order = order[j:] + order[:j]
        if i % 2:
            order.reverse()
        row = dict(load=os.getloadavg()[0])
        for case in order:
            row[case] = trial(case, reference)
        report["rounds"].append(row)
        (WORK / "results.json").write_text(json.dumps(report, indent=2) + "\n")
