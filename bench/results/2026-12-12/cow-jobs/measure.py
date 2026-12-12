"""One full unprofiled self-build per fresh process. Sample PSS separately."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "goose-workers"))
from run import FLAGS, REFERENCE, load

W = Path("build/cow-jobs").resolve()
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("guest", choices=["jobs", "lean"])
cli.add_argument("--regular", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
args = cli.parse_args()
MODE = args.guest
JOBS = {"jobs": "2", "lean": "8"}[MODE]
GUEST = W / f"{MODE}.wasm"
SIZES = [108416880] + ([152616583] * 3 if MODE == "lean" else [])
REGULAR = args.regular
CASES = ["keep", "drop"] if REGULAR else ["keep", "drop", "cow", "direct"]
HOSTS = dict(zip(CASES, map(Path.resolve, REGULAR))) if REGULAR else dict.fromkeys(CASES, W / "direct")
NAME = MODE + ("-regular" if REGULAR else "")


def trial(case, ref, sample):
    output = W / "rebuilt.wasm"
    stats = W / "stats.json"
    output.unlink(missing_ok=True)
    stats.unlink(missing_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    for key in ("GOOSE_KEEP", "GOOSE_COW", "GOOSE_DIRECT"):
        env.pop(key, None)
    if not REGULAR:
        env["GOOSE_PACKET_STATS"] = "1"
    if not REGULAR and case != "drop":
        env["GOOSE_" + case.upper()] = "1"
    if case == "direct":
        env["GOOSE_COW"] = "1"
    cmd = [HOSTS[case], "--memory-limit-mib", "262144", "--threads", "8",
           GUEST, "--", "selfhost/main.goose", *FLAGS, "--jobs", JOBS,
           "--wasm-stats", stats, "-o", output]
    peak = samples = 0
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
                for field in fields:
                    if field.startswith("Pss:"):
                        peak = max(peak, int(field.split()[1]))
                        samples += 1
                time.sleep(.02)
        else:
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
    sizes = {"capture": [], "deliver": []}
    info = {} if REGULAR else dict(capture=0, deliver=0)
    for line in stderr.splitlines():
        stage, size, duration = line.split()
        if not sizes[stage]:
            info["first_" + stage] = int(duration) / 1e9
        sizes[stage].append(int(size))
        info[stage] += int(duration) / 1e9
    if not REGULAR and any(sorted(values) != SIZES for values in sizes.values()):
        raise ValueError(stderr)
    if sample:
        if not peak:
            raise ValueError("No PSS samples")
        print(case, round(peak / 1024), "MiB", flush=True)
        return dict(peak_pss_kib=peak, samples=samples)
    cpu = usage.ru_utime + usage.ru_stime
    info.update(wall=wall, cpu=cpu, system=usage.ru_stime, minor_faults=usage.ru_minflt,
                background_cpus=(busy_end - busy - cpu) / (end - start),
                pressure=(pressure_end - pressure) / (end - start))
    info.update({k[:-3]: v / 1e9 for k, v in stats.items() if k.endswith("_ns")})
    keys = ("wall", "cpu", "capture", "deliver", "background_cpus")
    print(case, *(round(info[k], 4) for k in keys if k in info), flush=True)
    return {k: round(v, 7) for k, v in info.items()}


def main():
    ref = (W / "base.wasm").read_bytes()
    if sha256(ref).hexdigest() != REFERENCE:
        raise ValueError("Unexpected output reference")
    digests = {p.name: sha256(p.read_bytes()).hexdigest() for p in (GUEST, W / "base.wasm")}
    if REGULAR:
        digests.update({key: sha256(p.read_bytes()).hexdigest() for key, p in HOSTS.items()})
    else:
        digests["direct"] = sha256((W / "direct").read_bytes()).hexdigest()
    report = dict(sha256=digests, memory=[], rounds=[])
    if not REGULAR:
        report["packet_bytes"] = SIZES
    for sample, count in [(False, 4), (True, 2)]:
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
