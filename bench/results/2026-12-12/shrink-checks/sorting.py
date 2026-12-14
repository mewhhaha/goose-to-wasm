"""Recheck the slowest example on the same logical CPU in each pair."""

import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

from engine import digest, ROOT


def sample():
    out = {}
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("cpu") and line[3].isdigit():
            fields = line.split()
            nums = [int(x) for x in fields[1:9]]
            out[int(fields[0][3:])] = sum(nums) - nums[3] - nums[4]
    return out


def run(before, after, wasm, dest, rounds):
    cpus = os.sched_getaffinity(0)
    hosts = [("before", before), ("after", after)]
    report = {"sha256": {k: digest(v) for k, v in [*hosts, ("wasm", wasm)]}, "runs": []}
    expected = (ROOT / "examples/expected/sorting.out").read_bytes()
    with tempfile.TemporaryDirectory() as work:
        timing = Path(work) / "timing.json"
        for i in range(rounds):
            first = sample()
            time.sleep(.2)
            last = sample()
            cpu = min(cpus, key=lambda x: (last[x] - first[x], (x - i) % len(last)))
            os.sched_setaffinity(0, {cpu})
            try:
                for key, host in hosts[::-1] if i % 2 else hosts:
                    timing.unlink(missing_ok=True)
                    output = subprocess.check_output([host, "--timing-json", timing, wasm], cwd=work)
                    if output != expected:
                        raise ValueError(f"{key} changed output")
                    v = json.loads(timing.read_text())
                    report["runs"].append(dict(name="sorting", host=key, round=i+1, core=cpu,
                                               run_ns=v["run_ns"], cpu_ns=v["cpu_ns"], retired=v["retired"]))
            finally:
                os.sched_setaffinity(0, cpus)
            dest.write_text(json.dumps(report, indent=2) + "\n")
    for key, _ in hosts:
        print(key, statistics.median(r["cpu_ns"] for r in report["runs"] if r["host"] == key) / 1e6)


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:5]), int(sys.argv[5]))
