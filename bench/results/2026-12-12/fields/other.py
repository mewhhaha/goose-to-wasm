"""Measure job limits and a small program with fresh, uncached compilers on Linux."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stage-speed"))
import measure


def run(folder, rounds):
    os.environ["GOOSEW_DAEMON"] = "0"
    guest = [folder / "quick", "--threads", "8", "--memory-limit-mib", "262144"]
    sources = folder / "frozen"
    ref = folder / "check.wasm"
    assert measure.digest(ref) == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    files = ("goosew", "base.wasm", "guest.wasm", "quick", "check.wasm")
    report = dict(sha256={p: measure.digest(folder / p) for p in files}, runs=[])
    flags = measure.FLAGS[:]
    for program in ["selfhost/main.goose", "examples/squares.goose"]:
        full = program == flags[0]
        if full:
            expected = ref.read_bytes()
            jobs = [1, 2, 4, 8]
            paths = [("native", [folder / "goosew"]), ("fast", [*guest, folder / "guest.wasm", "--"])]
        else:
            sources = folder / "small"
            measure.FLAGS[0] = program
            report["sha256"][program] = measure.digest(sources / program)
            target = folder / "squares.wasm"
            subprocess.run([folder / "goosew", *measure.FLAGS, "--jobs", "1", "-o", target],
                           cwd=sources, check=True)
            expected = target.read_bytes()
            report["sha256"][target.name] = measure.digest(target)
            jobs = [1]
            paths = [("before", [*guest, folder / "base.wasm", "--"]),
                     ("after", [*guest, folder / "guest.wasm", "--"])]
        modes = [(label, cmd, n) for n in jobs for label, cmd in paths]
        for i in range(rounds):
            rotate = (i // 2) % len(modes)
            order = modes[rotate:] + modes[:rotate]
            for label, cmd, n in (order[::-1] if i % 2 else order):
                start, busy = time.monotonic(), measure.busy()
                for _ in range(5):
                    time.sleep(1)
                    if (measure.busy() - busy) / (time.monotonic() - start) <= 4.5:
                        break
                    start, busy = time.monotonic(), measure.busy()
                worker = n > 1 and label == "fast"
                row = measure.trial(cmd, n, worker, folder, sources, expected)
                stats = json.loads((folder / "stats.json").read_text())
                finalized = stats.get("worker_finalized", 0)
                if finalized != (2913 if worker and n >= 3 else 0):
                    raise ValueError(f"Unexpected finalizer for {label} at {n} jobs")
                row.update(mode=label, program=program, jobs=n, round=i + 1, finalized=finalized)
                report["runs"].append(row)
                (folder / "other.json").write_text(json.dumps(report, indent=2) + "\n")
                print(program, i + 1, label, n, round(row["wall"], 3), flush=True)
    measure.FLAGS[:] = flags


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
