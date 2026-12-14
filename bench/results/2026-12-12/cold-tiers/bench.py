"""Fresh Linux compiler rebuilds. Alternate order, keep every trial, verify the output."""

import json
from pathlib import Path
import os
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stage-speed"))
from measure import trial, digest, busy


def pressure():
    return (
        int(Path("/proc/pressure/cpu").read_text().splitlines()[0].split("total=")[1])
        / 1e6
    )


def run(root, output, rounds, modes, wait):
    src = root / "frozen"
    ref = root / "check.wasm"
    assert (
        digest(ref)
        == "27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c"
    )
    report = dict(
        source="aeb051c4d6aace8fea3663910425b069433c6cba",
        sha256={"check.wasm": digest(ref)},
        runs=[],
    )
    start = time.monotonic()
    for i in range(rounds):
        order = modes[i // 2 % len(modes) :] + modes[: i // 2 % len(modes)]
        for spec in order[::-1] if i % 2 else order:
            name, host, guest, jobs = spec.split(",")
            jobs = int(jobs or 2)
            for path in (host, guest):
                report["sha256"][path] = digest(root / path)
            timing = root / "timing.json"
            timing.unlink(missing_ok=True)
            cmd = [
                root / host,
                "--memory-limit-mib",
                "262144",
                "--threads",
                "8",
                "--timing-json",
                timing,
                root / guest,
                "--",
            ]
            while True:
                a, b, t = busy(), pressure(), time.monotonic()
                time.sleep(1 if wait else 0.1)
                dt = time.monotonic() - t
                load = (busy() - a) / dt
                stalled = (pressure() - b) / dt
                if not wait or (load <= 3.5 and stalled <= 0.03):
                    break
                if time.monotonic() - start > wait:
                    return
            row = trial(cmd, jobs, True, root, src, ref.read_bytes())
            stats = json.loads((root / "stats.json").read_text())
            if jobs > 2:
                if (
                    stats["life_workers"] != min(3, jobs - 2)
                    or stats["life_fallbacks"]
                    or not stats["life_frames"]
                ):
                    raise ValueError("Unexpected validation scheduling")
                row.update(
                    {
                        k: stats[k]
                        for k in ("life_workers", "life_fallbacks", "life_frames")
                    }
                )
            row["jobs"] = jobs
            row.update(json.loads(timing.read_text()))
            row.update(mode=name, round=i + 1, pre_cpu=load, pre_pressure=stalled)
            report["runs"].append(row)
            output.write_text(json.dumps(report, indent=2) + "\n")
            print(
                i + 1,
                name,
                *(round(row[k], 3) for k in ("wall", "cpu", "other_cpus")),
                row["instructions"],
                flush=True,
            )


if __name__ == "__main__":
    os.environ["GOOSEW_DAEMON"] = "0"
    run(
        Path(sys.argv[1]).resolve(),
        Path(sys.argv[2]),
        int(sys.argv[3]),
        sys.argv[4:],
        float(os.getenv("WAIT", "0")),
    )
