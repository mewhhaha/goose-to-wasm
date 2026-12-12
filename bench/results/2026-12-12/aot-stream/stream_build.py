"""Measure full Goose self-builds in fresh processes, alternating order."""

import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "aot-overlap"))
from bench import ELF, FLAGS, LIB, busy, digest, instructions


def build(root, key):
    directory = root / ("stock" if key == "stock" else "lab")
    exe = directory / "goosew-aot-jobs"
    lib = directory / LIB
    env = dict(
        os.environ,
        GOOSEW_DAEMON="0",
        GOOSEW_JOB_TRACE="1",
        GOOSEW_WTIME_AOT_LIB=str(lib),
        WTIME_AOT_TIMINGS="1",
        GOOSE_STREAM=key.removesuffix("s") if key != "stock" else "0",
    )
    env.pop("WTIME_AOT_BIN", None)
    env.pop("GOOSE_STABLE", None)
    if key.endswith("s"):
        env["GOOSE_STABLE"] = "1"
    output = root / "out"
    output.unlink(missing_ok=True)
    with (root / "log").open("wb") as log:
        fd = instructions()
        before = busy()
        start = time.monotonic()
        cmd = [exe, *FLAGS, "--target", "aot-x64", "--jobs", "8", "-o", output]
        with subprocess.Popen(
            cmd, cwd=root / "frozen", env=env, stderr=log, stdin=subprocess.DEVNULL
        ) as p:
            _, status, u = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        after = busy()
        (count,) = struct.unpack("Q", os.read(fd, 8))
        os.close(fd)
    trace = (root / "log").read_text()
    if p.returncode or "job used " not in trace or digest(output) != ELF:
        raise RuntimeError(cmd, trace)
    if key not in ("0", "stock") and "job prefix " not in trace:
        raise RuntimeError("No prefix", trace)
    cpu = u.ru_stime + u.ru_utime
    return {
        "wall": wall,
        "cpu": cpu,
        "other": (after - before - cpu) / wall,
        "insns": count,
        "rss": u.ru_maxrss,
        "trace": trace.splitlines(),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    modes = sys.argv[4:]
    data = {
        "elf": ELF,
        "binaries": {
            str(f.relative_to(root)): digest(f)
            for d in ["stock", "lab"]
            for f in [root / d / "goosew-aot-jobs", root / d / LIB]
        },
        "rounds": [],
    }
    for i in range(int(sys.argv[3])):
        order = modes if i % 2 == 0 else modes[::-1]
        row = {k: build(root, k) for k in order}
        data["rounds"].append(row)
        Path(sys.argv[2]).write_text(json.dumps(data, indent=2) + "\n")
        print(
            i,
            [
                (
                    k,
                    round(v["wall"], 3),
                    round(v["other"], 1),
                    round(v["insns"] / 1e9, 3),
                )
                for k, v in row.items()
            ],
            flush=True,
        )
    for k in modes:
        print(
            k,
            {
                m: round(
                    100 * median(r[k][m] / r[modes[0]][m] - 1 for r in data["rounds"]),
                    3,
                )
                for m in ["wall", "cpu", "insns", "rss"]
            },
        )
