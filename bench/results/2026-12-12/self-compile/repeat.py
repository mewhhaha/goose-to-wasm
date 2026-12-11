"""Repeat the standard full builds in low-contention windows on Linux."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import sys
import time

PREVIOUS = Path(__file__).resolve().parents[2] / "2026-12-11"
sys.path.insert(0, str(PREVIOUS / "readme"))
from run import CASES as WORKERS, EXPECTED, REV, RUNNERS, WORK, control, sample, trial

CASES = ("native8", "native1", "stock", "precompiled")
ROUNDS = 8
MAX_BACKGROUND = 3.5  # busy logical CPUs on the 16-thread reference machine
MAX_PRESSURE = 0.03  # fraction of the interval when runnable tasks waited for CPU
TICKS = os.sysconf("SC_CLK_TCK")


def counters():
    cpu = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    busy = sum(cpu) - cpu[3] - cpu[4]  # remove idle and I/O wait
    pressure = Path("/proc/pressure/cpu").read_text().splitlines()[0]
    waited = int(pressure.split("total=")[1])
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.monotonic(), busy, waited, usage.ru_utime + usage.ru_stime


def interval(before):
    elapsed, busy, waited, child = (b - a for a, b in zip(before, counters()))
    return dict(seconds=round(elapsed, 6), child_cpu_s=round(child, 6),
                background_cpus=round((busy / TICKS - child) / elapsed, 3),
                pressure=round(waited / 1e6 / elapsed, 5))


def wait_for_idle():
    while True:
        before = counters()
        time.sleep(1)
        pre = interval(before)
        if pre["background_cpus"] <= MAX_BACKGROUND and pre["pressure"] <= MAX_PRESSURE:
            return pre


def main(native, workers):
    os.environ["GOOSEW_DAEMON"] = "0"
    reference = (WORK / "base.wasm").read_bytes()
    if sha256(reference).hexdigest() != EXPECTED["base"]:
        raise ValueError("Unexpected Wasm compiler")
    hosts = {k: sha256(p.read_bytes()).hexdigest() for k, p in
             {"native": native, "stock": RUNNERS["stock"]}.items()}
    report = dict(source=REV, hosts=hosts, module=EXPECTED["base"], bytes=len(reference),
                  logical_cpus=os.cpu_count(), max_background=MAX_BACKGROUND,
                  max_pre_pressure=MAX_PRESSURE, rounds=[], excluded=[])
    if workers:
        output = WORK / "workers.json"
        cases = tuple(WORKERS)
        report["hosts"] = {k: sha256(p.read_bytes()).hexdigest() for k, p in RUNNERS.items()}
        guests = {k: sha256((WORK / f"{k}.wasm").read_bytes()).hexdigest() for k in EXPECTED}
        if guests != EXPECTED:
            raise ValueError("Unexpected worker image")
        report["guests"] = guests
    else:
        output = WORK / "repeat.json"
        cases = CASES
        wait_for_idle()
        control("precompiled", native, reference)
    for i in range(6 if workers else ROUNDS):
        j = i // 2 * (2 if workers else 1)
        order = cases[j:] + cases[:j]
        row = {}
        report["rounds"].append(row)
        for case in reversed(order) if i % 2 else order:
            while case not in row:
                pre = wait_for_idle()
                load = os.getloadavg()[0]
                before = counters()
                result = trial(case, reference) if case in WORKERS else control(case, native, reference)
                during = interval(before)
                result.update(pre=pre, during=during, load=load)
                if during["background_cpus"] <= MAX_BACKGROUND:
                    row[case] = result
                else:
                    report["excluded"].append(dict(round=i + 1, case=case, **result))
                output.write_text(json.dumps(report, indent=2) + "\n")

    if workers:
        report["memory"] = {}
        for case in ("stock", "copy4", "map4", "map8", "waves4"):
            wait_for_idle()
            report["memory"][case] = sample(case)
        output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("--workers", action="store_true", help="run the separate worker experiment")
    args = parser.parse_args()
    main(args.native.resolve(), args.workers)
