"""One full unprofiled self-build per fresh process. Sample PSS separately."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "goose-workers"))
from run import FLAGS, REFERENCE, load

W = Path("build/direct-tables").resolve()
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("guest", choices=["jobs", "lean"])
cli.add_argument("--compare", type=Path, help="include the regular host and test huge page advice")
cli.add_argument("--rounds", type=int, default=4)
args = cli.parse_args()
MODE = args.guest
JOBS = {"jobs": "2", "lean": "8"}[MODE]
GUEST = W / f"{MODE}.wasm"
SIZES = [108416880] + ([152616583] * 3 if MODE == "lean" else [])
TABLES = W / f"{MODE}-tables.wasm"
CASES = ["regular", "copy", "direct", "huge"] if args.compare else ["stock", "copy", "snapshot", "direct"]
NAME = MODE + ("-paired" if args.compare else "")
spawns = {}
if args.compare:
    # Desktop policies can depend on executable names. Use identical names
    # without changing scheduling policies, and check them during timing.
    regular = W / "regular/runner"
    regular.parent.mkdir(exist_ok=True)
    if args.compare.resolve() != regular:
        shutil.copy2(args.compare, regular)
    if regular.read_bytes() != args.compare.read_bytes():
        raise ValueError("Host copy mismatch")


def trial(case, ref, sample):
    output = W / "rebuilt.wasm"
    stats = W / "stats.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for key in ("TABLE_COPY", "TABLE_DIRECT", "TABLE_STATS", "TABLE_HUGE"):
        env.pop(key, None)
    if case in ("copy", "direct"):
        env["TABLE_" + case.upper()] = "1"
    if case == "huge":
        env.update(TABLE_HUGE="1", TABLE_DIRECT="1")
    if case != "regular":
        env["TABLE_STATS"] = "1"
    runner = regular if case == "regular" else W / "runner"
    cmd = [runner, "--memory-limit-mib", "262144", "--threads", "8",
           GUEST if case in ("stock", "regular") else TABLES, "--", "selfhost/main.goose", *FLAGS, "--jobs", JOBS,
           "--wasm-stats", stats, "-o", output]
    peak = samples = peak_backed = peak_swap = 0
    sched = []
    start, busy, pressure = load()
    with subprocess.Popen(cmd, cwd=W / "frozen", env=env, stdin=subprocess.DEVNULL,
                          stderr=subprocess.PIPE) as child:
        if sample:
            rollup = Path(f"/proc/{child.pid}/smaps_rollup")
            while child.poll() is None:
                try:
                    fields = rollup.read_text().splitlines()
                except (FileNotFoundError, ProcessLookupError):
                    break
                values = {row.split(":")[0]: int(row.split()[1]) for row in fields if row.startswith(("Pss", "SwapPss"))}
                if "Pss" not in values:
                    continue
                peak = max(peak, values["Pss"])
                samples += 1
                if args.compare:
                    # Include resident and unpopulated memfd allocations, even
                    # when the last private mapping of a page was overwritten.
                    peak_swap = max(peak_swap, values["SwapPss"])
                    files = {}
                    try:
                        for fd in (rollup.parent / "fd").iterdir():
                            try:
                                if not os.readlink(fd).startswith("/memfd:goose-packet"):
                                    continue
                                st = fd.stat()
                                files[st.st_dev, st.st_ino] = st.st_blocks // 2
                            except FileNotFoundError:
                                pass
                    except (FileNotFoundError, ProcessLookupError):
                        pass
                    peak_backed = max(peak_backed, values["Pss"] + values["SwapPss"] +
                                      max(0, sum(files.values()) - values["Pss_Shmem"]))
                time.sleep(.02)
        else:
            if args.compare:
                for _ in range(2):
                    time.sleep(.55)
                    sched.append([os.sched_getscheduler(child.pid), os.getpriority(os.PRIO_PROCESS, child.pid)])
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        end, busy_end, pressure_end = load()
        stderr = child.stderr.read().decode()
    if child.returncode or output.read_bytes() != ref:
        raise RuntimeError(cmd, stderr)
    stats = json.loads(stats.read_text())
    if not stats["worker_used"]:
        raise ValueError("Missing emission worker")
    if MODE == "lean" and (stats["life_workers"], stats["life_fallbacks"], stats["life_frames"]) != (3, 0, 1892):
        raise ValueError("Unexpected validation workload")
    events = []
    for line in stderr.splitlines():
        stage, *values = line.split()
        packet, count, shared, copied, reused = map(int, values)
        size = SIZES[len(events)]
        if stage != "spawn" or packet + shared + copied + reused - 8 * count != size:
            raise ValueError(line)
        if case in ("direct", "snapshot", "copy", "huge") and count == 0:
            raise ValueError("Tables disabled")
        events.append(dict(packet=packet, tables=count, direct=shared, copied=copied, reused=reused))
    if case != "regular" and len(events) != len(SIZES):
        raise ValueError(stderr)
    if events != spawns.setdefault(case, events):
        raise ValueError("Inconsistent transfers")
    info = {}
    if sample:
        if not peak:
            raise ValueError("No PSS samples")
        print(case, round(peak / 1024), "MiB", flush=True)
        info.update(peak_pss_kib=peak, samples=samples)
        if args.compare:
            info.update(peak_including_backing_kib=peak_backed, peak_swap_pss_kib=peak_swap)
        return info
    cpu = usage.ru_utime + usage.ru_stime
    info.update(wall=wall, cpu=cpu, system=usage.ru_stime, minor_faults=usage.ru_minflt,
                background_cpus=(busy_end - busy - cpu) / (end - start),
                pressure=(pressure_end - pressure) / (end - start))
    info.update({k[:-3]: v / 1e9 for k, v in stats.items() if k.endswith("_ns")})
    keys = ("wall", "cpu", "worker_send", "life_send", "background_cpus")
    print(case, *(round(info[k], 4) for k in keys if k in info), flush=True)
    result = {k: round(v, 7) for k, v in info.items()}
    if sched:
        print("policy and nice", sched, flush=True)
        result["scheduling"] = sched
    return result


def main():
    ref = (W / "base.wasm").read_bytes()
    if sha256(ref).hexdigest() != REFERENCE:
        raise ValueError("Unexpected output reference")
    paths = [GUEST, TABLES, W / "runner", W / "base.wasm", W / "generator.wasm"]
    digests = {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}
    if args.compare:
        digests["regular"] = sha256(regular.read_bytes()).hexdigest()
    report = dict(sha256=digests, memory=[], rounds=[], spawns=spawns)
    for sample, count in [(False, args.rounds), (True, 2)]:
        for i in range(count):
            offset = 0 if sample else i % len(CASES)
            order = CASES[offset:] + CASES[:offset]
            if sample and i:
                order.reverse()
            row = {case: trial(case, ref, sample) for case in order}
            report["memory" if sample else "rounds"].append(row)
            (W / f"{NAME}-results.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
