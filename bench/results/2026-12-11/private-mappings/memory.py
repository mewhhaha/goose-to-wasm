"""Sample physical memory separately from timed builds on Linux."""
from guest import WORK, ARGS
from measure import RUNNERS, CASES
import json
import os
from pathlib import Path
import subprocess
import time


def sample(case):
    mode, module, jobs = CASES[case]
    path = WORK / "memory-output.wasm"
    path.unlink(missing_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON="0")
    env.pop("BENCH_LEAN_LOOPS", None)
    env.pop("GOOSE_BENCH_FULL_COPY", None)
    cmd = [RUNNERS[mode], "--memory-limit-mib", "262144", WORK / (module + ".wasm"),
           "--", *ARGS, "--jobs", str(jobs), "-o", path]
    peak, samples = 0, 0
    with subprocess.Popen(cmd, cwd=WORK / "frozen", env=env, stdin=subprocess.DEVNULL) as p:
        rollup = Path(f"/proc/{p.pid}/smaps_rollup")
        while p.poll() is None:
            try:
                fields = rollup.read_text().splitlines()
            except (FileNotFoundError, ProcessLookupError):
                break
            for line in fields:
                if line.startswith("Pss:"):
                    peak = max(peak, int(line.split()[1]))
                    samples += 1
            time.sleep(.02)
    if p.returncode or not peak or path.read_bytes() != (WORK / "base.wasm").read_bytes():
        raise RuntimeError(case)
    return dict(peak_pss_kib=peak, samples=samples)


if __name__ == "__main__":
    data = {}
    for case in ("stock", "copy4", "map4", "map8", "waves4"):
        data[case] = sample(case)
        (WORK / "memory.json").write_text(json.dumps(data, indent=2) + "\n")
