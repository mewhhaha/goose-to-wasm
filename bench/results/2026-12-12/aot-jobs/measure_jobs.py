"""Interleave full -O2 builds or sample proportional memory in separate runs."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aot-overlap"))
from bench import FLAGS, LIB, ELF, busy, digest, instructions


def pss(pid):
    proc = Path("/proc") / str(pid)
    try:
        children = (proc / "task" / str(pid) / "children").read_text().split()
        lines = (proc / "smaps_rollup").read_text().splitlines()
    except (ProcessLookupError, FileNotFoundError):
        return 0
    return sum(int(s.split()[1]) for s in lines if s.startswith("Pss:")) + sum(pss(c) for c in children)


def tools(root, mode):
    if mode == "stock":
        return root / "stock", root / "stock.so"
    if mode == "fork":
        return root / "overlap", root / "ffi/target/release" / LIB
    if mode == "new":
        return root / "thread/goosew-aot-jobs", root / "thread" / LIB
    raise ValueError(mode)


def run(root, mode, memory):
    compiler, library = tools(root, mode)
    env = dict(os.environ, GOOSEW_DAEMON="0", GOOSEW_WTIME_AOT_LIB=str(library),
               GOOSEW_JOB_TRACE="1", GOOSE_PROBE="overlap", PROBE_TRACE="1", PROBE_CHECK_JOBS="1")
    for key in ["WTIME_AOT_BIN", "WTIME_AOT_TIMINGS"]:
        env.pop(key, None)
    out = root / "thread/test.elf"
    out.unlink(missing_ok=True)
    cmd = [compiler, *FLAGS, "--jobs", "8", "--target", "aot-x64", "-o", out]
    peak = 0
    with (root / "thread/log").open("wb") as log:
        fd = None if memory else instructions()
        before = busy()
        start = time.monotonic()
        with subprocess.Popen(cmd, cwd=root/"frozen", env=env, stdin=subprocess.DEVNULL, stderr=log) as p:
            if memory:
                while p.poll() is None:
                    peak = max(peak, pss(p.pid))
                    time.sleep(0.02)
            else:
                _, status, usage = os.wait4(p.pid, 0)
                p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        after = busy()
        if fd is not None:
            count, = struct.unpack("Q", os.read(fd, 8))
            os.close(fd)
    log = (root / "thread/log").read_text()
    if p.returncode or digest(out) != ELF:
        raise RuntimeError(mode, p.returncode, log)
    trace = {}
    for line in log.splitlines():
        if line.startswith(("probe ", "job ")):
            kind, name, value = line.split()
            trace[name] = float(value) / (1e6 if kind == "job" else 1)
    if mode != "stock" and "used" not in trace:
        trace["fallback"] = True
    if memory:
        return dict(mode=mode, peak_pss_kib=peak, trace_ms=trace)
    cpu = usage.ru_utime + usage.ru_stime
    return dict(mode=mode, wall=wall, cpu=cpu, other_cpus=(after-before-cpu)/wall,
                instructions=count, trace_ms=trace)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("rounds", type=int)
    cli.add_argument("modes", nargs="+", choices=("stock", "fork", "new"))
    cli.add_argument("--memory", action="store_true")
    args = cli.parse_args()
    root = args.root.resolve()
    data = dict(input="aeb051c4d6aace8fea3663910425b069433c6cba", elf=ELF,
                sha256={str(f.relative_to(root)): digest(f) for m in args.modes for f in tools(root, m)},
                rounds=[])
    for i in range(args.rounds):
        j = i // 2 % len(args.modes)
        order = args.modes[j:] + args.modes[:j]
        rows = []
        data["rounds"].append(rows)
        for mode in order[::-1] if i % 2 else order:
            row = run(root, mode, args.memory)
            rows.append(row)
            print(i+1, mode, *(round(row[k], 3) for k in ("wall", "cpu", "other_cpus", "peak_pss_kib") if k in row),
                  row["trace_ms"], flush=True)
            args.output.write_text(json.dumps(data, indent=2)+"\n")
