"""Measure fresh Direct Wasm64 self-builds on Linux. See COMPILE_LAB.md."""

import argparse
import ctypes
import hashlib
import json
import os
import platform
import struct
import subprocess as sp
import tempfile
import time
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
SOURCE = "aeb051c4d6aace8fea3663910425b069433c6cba"
EXPECTED = "5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f"
FLAGS = [
    "selfhost/main.goose",
    "--stdlib",
    "stdlib",
    "-O2",
    "--wasm-memory64",
    "--wasm-max-pages",
    "4194304",
    "--target",
    "wasm-direct",
    "--jobs",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def instructions():
    # perf_event_open: disabled, inherit across fork and threads, exclude
    # kernel/hypervisor, enable on exec. The parent stays disabled.
    attr = ctypes.create_string_buffer(128)
    struct.pack_into("IIQQQQQ", attr, 0, 0, 128, 1, 0, 0, 0, 1 | 2 | 32 | 64 | 4096)
    return ctypes.CDLL(None).syscall(298, ctypes.byref(attr), 0, -1, -1, 0)


def busy():
    with open("/proc/stat") as f:
        ticks = list(map(int, f.readline().split()[1:9]))
    return sum(ticks[:3] + ticks[5:]) / os.sysconf("SC_CLK_TCK")


def measure(compiler, flags, work, expected, probe=None):
    out = work / "out.wasm"
    out.unlink(missing_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    command = [compiler, *flags, "-o", out]
    fds = ()
    if probe:
        env.update(
            LD_PRELOAD=str(work / "probe.so"), GOOSE_PROBE_FD=str(probe.fileno())
        )
        fds = (probe.fileno(),)
        command += ["--wasm-stats", "stats.json"]
    fd = -1 if probe else instructions()
    count = None
    try:
        before = busy()
        start = time.monotonic_ns()
        with sp.Popen(command, cwd=work, env=env, pass_fds=fds) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            end = time.monotonic_ns()
            proc.returncode = os.waitstatus_to_exitcode(status)
        total = busy() - before
        if proc.returncode:
            raise sp.CalledProcessError(proc.returncode, command)
        if fd >= 0:
            raw = os.read(fd, 8)
            if len(raw) == 8:
                count = struct.unpack("Q", raw)[0] or None
    finally:
        if fd >= 0:
            os.close(fd)
    actual = digest(out)
    if actual != expected:
        raise ValueError(f"{compiler} produced {actual}, expected {expected}")
    seconds = (end - start) / 1e9
    cpu = usage.ru_utime + usage.ru_stime
    return {
        "start_ns": start,
        "wall_ms": seconds * 1000,
        "cpu_ms": cpu * 1000,
        "other_cpus": max(0, (total - cpu) / seconds),
        "instructions": count,
        "minor_faults": usage.ru_minflt,
        "rss_kib": usage.ru_maxrss,
        "sha256": actual,
    }


def summary(rounds):
    if not rounds:
        return {}
    metrics = [
        "wall_ms",
        "cpu_ms",
        "instructions",
        "minor_faults",
        "rss_kib",
        "other_cpus",
    ]
    result = {}
    for key in rounds[0]:
        rows = [r[key] for r in rounds]
        result[key] = {
            k: median(r[k] for r in rows)
            for k in metrics
            if all(r[k] is not None for r in rows)
        }
        times = [r["wall_ms"] for r in rows]
        result[key]["range_ms"] = [min(times), max(times)]
    if "candidate" in result:
        result["paired_reduction_pct"] = {
            k: median(100 * (1 - r["candidate"][k] / r["baseline"][k]) for r in rounds)
            for k in metrics[:-1]
            if k in result["candidate"] and all(r["baseline"][k] for r in rounds)
        }
    return result


def compare(args, data, drivers, work):
    cap = min(2, len(data["affinity"]) / 8)
    data.update(cap=cap, rejected=[], rounds=[], skipped_windows=0, complete=False)
    deadline = time.monotonic() + args.wait
    report = args.out / "bench.json"
    while len(data["rounds"]) < args.rounds:
        if not args.quick:
            if time.monotonic() >= deadline:
                break
            before = busy()
            start = time.monotonic()
            time.sleep(0.35)
            if (busy() - before) / (time.monotonic() - start) > cap:
                data["skipped_windows"] += 1
                continue
        order = list(drivers)
        if len(data["rounds"]) % 2:
            order.reverse()
        pair = {
            key: measure(drivers[key], data["flags"], work, args.expected)
            for key in order
        }
        accepted = args.quick or all(r["other_cpus"] <= cap for r in pair.values())
        data["rounds" if accepted else "rejected"].append(pair)
        print(
            "kept" if accepted else "rejected",
            *(
                f"{key} {r['wall_ms']:.2f} ms ({r['other_cpus']:.2f} other CPUs)"
                for key, r in pair.items()
            ),
            flush=True,
        )
        report.write_text(json.dumps(data, indent=2) + "\n")
    data["complete"] = len(data["rounds"]) == args.rounds
    if data["complete"]:
        data["summary"] = summary(data["rounds"])
        print(
            "Ungated diagnostics" if args.quick else "Low contention",
            json.dumps(data["summary"], indent=2),
        )
    report.write_text(json.dumps(data, indent=2) + "\n")
    if not data["complete"]:
        raise SystemExit(
            f"Load gate timed out. Kept {len(data['rounds'])}/{args.rounds} rounds in {report}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["bench", "profile"])
    parser.add_argument("--compiler", type=Path, default=Path("build/bin/goosew"))
    parser.add_argument(
        "--candidate", type=Path, help="second compiler for paired bench runs"
    )
    parser.add_argument("--out", type=Path, required=True, help="new results directory")
    parser.add_argument("--jobs", default="auto")
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--revision", default=SOURCE)
    parser.add_argument("--expected", default=EXPECTED, help="required output SHA-256")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="bench without a load gate for diagnostic counts",
    )
    parser.add_argument(
        "--wait",
        type=int,
        default=120,
        help="seconds to start all low-contention rounds",
    )
    parser.add_argument(
        "--goal-ms", type=float, help="wall time target for the profile model"
    )
    args = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        parser.error("requires Linux x86-64")
    if (
        args.rounds < 1
        or args.wait < 1
        or (args.goal_ms is not None and not 0 < args.goal_ms < float("inf"))
    ):
        parser.error("rounds, wait and goal must be positive")
    if (
        args.mode == "profile"
        and (args.quick or args.candidate)
        or args.mode == "bench"
        and args.goal_ms
    ):
        parser.error(
            "--candidate and --quick require bench, --goal-ms requires profile"
        )
    drivers = {"baseline": args.compiler.resolve(strict=True)}
    if args.candidate:
        drivers["candidate"] = args.candidate.resolve(strict=True)
    git = ["git", "-C", HERE.parent]
    source = sp.check_output(
        [
            *git,
            "rev-parse",
            "--verify",
            "--end-of-options",
            args.revision + "^{commit}",
        ],
        text=True,
    ).strip()
    cpu = next(
        (
            s.split(":", 1)[1].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        None,
    )
    data = {
        "mode": args.mode,
        "quick": args.quick,
        "source": source,
        "flags": [*FLAGS, args.jobs],
        "requested": args.rounds,
        "host": platform.platform(),
        "cpu": cpu,
        "affinity": sorted(os.sched_getaffinity(0)),
        "tools": {k: digest(v) for k, v in drivers.items()},
        "env": {
            k: v
            for k, v in os.environ.items()
            if k in ("GOOSEW_HUGE_PAGES", "MALLOC_ARENA_MAX", "LD_PRELOAD")
        },
    }
    args.out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        archive = sp.check_output(
            [*git, "archive", source, "selfhost/*.goose", "stdlib", "native"]
        )
        sp.run(["tar", "xf", "-"], input=archive, cwd=work, check=True)
        data["warmup"] = {
            k: measure(v, data["flags"], work, args.expected)
            for k, v in drivers.items()
        }
        if args.mode == "bench":
            compare(args, data, drivers, work)
        else:
            from compile_profile import profile

            profile(args, data, drivers["baseline"], work, measure)


if __name__ == "__main__":
    main()
