"""Time one full build at a time, rotating standard and experimental compilers."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "private-mappings"))
from guest import ARGS, EXPECTED, REV, WORK
from measure import CASES, RUNNERS, trial
from memory import sample


def control(case, native, reference):
    output = WORK / "control.wasm"
    output.unlink(missing_ok=True)
    if case == "precompiled":
        cmd = [RUNNERS["stock"], "--memory-limit-mib", "262144", WORK / "base.wasm",
               "--cache", WORK / "control.cache", "--"]
    else:
        cmd = [native]
    cmd.extend([*ARGS, "--jobs", "8" if case == "native8" else "1",
                "--wasm-stats", WORK / "control.stats", "-o", output])
    start = time.perf_counter()
    subprocess.run(cmd, check=True, cwd=WORK / "frozen", stdin=subprocess.DEVNULL)
    wall = time.perf_counter() - start
    if output.read_bytes() != reference:
        raise RuntimeError(case)
    print(case, round(wall, 4), flush=True)
    return {"wall": round(wall, 6)}


def main(native):
    os.environ["GOOSEW_DAEMON"] = "0"
    guests = {k: sha256((WORK / f"{k}.wasm").read_bytes()).hexdigest() for k in EXPECTED}
    if guests != EXPECTED:
        raise ValueError(guests)
    reference = (WORK / "base.wasm").read_bytes()
    hosts = {k: sha256(p.read_bytes()).hexdigest() for k, p in dict(RUNNERS, native=native).items()}
    report = dict(source=REV, guests=guests, hosts=hosts, bytes=len(reference), rounds=[])
    control("precompiled", native, reference)
    cases = [*CASES, "native1", "precompiled", "native8"]
    for i in range(6):
        j = i // 2 * 3
        order = cases[j:] + cases[:j]
        row = dict(load=os.getloadavg()[0])
        for case in reversed(order) if i % 2 else order:
            row[case] = trial(case, reference) if case in CASES else control(case, native, reference)
        report["rounds"].append(row)
        (WORK / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    report["memory"] = {case: sample(case) for case in ("stock", "copy4", "map4", "map8", "waves4")}
    (WORK / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
