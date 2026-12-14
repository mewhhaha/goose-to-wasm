"""Fresh full compiler builds, with a separate prepared-code control."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stage-speed"))
from measure import ROOT, trial, busy, digest


def pressure():
    return int(Path("/proc/pressure/cpu").read_text().splitlines()[0].split("total=")[1]) / 1e6


def measure(folder, native, rounds):
    os.environ["GOOSEW_DAEMON"] = "0"
    guest, v8 = folder / "guest.wasm", folder / "v8.wasm"
    cache = folder / "regular.aot"
    cache.unlink(missing_ok=True)
    ref = folder / "check.wasm"
    assert digest(ref) == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    source = folder / "frozen"
    timing = folder / "engine.json"
    opts = ["--threads", "8", "--memory-limit-mib", "262144", "--timing-json", timing]
    regular = [folder / "stock", *opts]
    quick = [folder / "quick", *opts]
    specs = {
        "native-1": ([native], 1, False),
        "native-8": ([native], 8, False),
        "v8-3": (["node", ROOT / "scripts/run_wasm.mjs", "--threads", "8", v8, "--"], 3, True),
        "regular-3": ([*regular, guest, "--"], 3, True),
        "quick-3": ([*quick, guest, "--"], 3, True),
        "quick-2": ([*quick, guest, "--"], 2, True),
        "prepared-3": ([*regular, "--cache", cache, guest, "--"], 3, True),
    }
    trial(*specs["prepared-3"], folder, source, ref.read_bytes())
    assert cache.is_file()
    wait = int(os.getenv("WAIT", "0"))
    report = dict(
        source="aeb051c4d6aace8fea3663910425b069433c6cba",
        sha256={p.name: digest(p) for p in (ref, native, guest, v8, folder / "stock", folder / "quick")},
        node=subprocess.check_output(["node", "--version"], text=True).strip(),
        wait=wait, runs=[],
    )
    for i in range(rounds):
        names = list(specs)
        order = names[i % len(names):] + names[:i % len(names)]
        for mode in order[::-1] if i % 2 else order:
            cmd, jobs, worker = specs[mode]
            timing.unlink(missing_ok=True)
            gate = time.monotonic()
            while True:
                cpu, stall, t0 = busy(), pressure(), time.monotonic()
                time.sleep(1 if wait else .1)
                dt = time.monotonic() - t0
                load, stalled = (busy() - cpu) / dt, (pressure() - stall) / dt
                if (load <= 3.5 and stalled <= .03) or time.monotonic() - gate >= wait:
                    break
            row = trial(cmd, jobs, worker, folder, source, ref.read_bytes())
            stats = json.loads((folder / "stats.json").read_text())
            n = stats.get("worker_finalized", 0)
            if n != (2913 if worker and jobs == 3 else 0):
                raise ValueError(f"{mode} finalized {n} functions")
            if cmd[0] in (regular[0], quick[0]):
                row.update(json.loads(timing.read_text()))
            report["runs"].append(dict(mode=mode, round=i + 1, jobs=jobs, finalized=n,
                                       pre_cpu=load, pre_pressure=stalled, **row))
            (folder / "controls.json").write_text(json.dumps(report, indent=2) + "\n")
            print(i + 1, mode, round(row["wall"], 3), round(row["other_cpus"], 2), flush=True)


if __name__ == "__main__":
    measure(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]))
