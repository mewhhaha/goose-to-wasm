"""Measure optional AOT worker selection on Linux x86-64, including launch and exit."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "selfhost/aot-jobs"))
from check import chain
sys.path.insert(0, str(HERE.parent / "aot-overlap"))
from bench import FLAGS, ELF, busy, digest, instructions


def build(compiler, flags, cwd, out, env):
    out.unlink(missing_ok=True)
    cmd = [compiler, *flags, "--jobs", "8", "--target", "aot-x64", "-o", out]
    with (out.parent / "log").open("wb") as log:
        fd = instructions()
        before = busy()
        start = time.monotonic()
        with subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stderr=log) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        after = busy()
        count, = struct.unpack("Q", os.read(fd, 8))
        os.close(fd)
    log = (out.parent / "log").read_text()
    if proc.returncode or "job discarded " in log:
        raise RuntimeError(cmd, log)
    cpu = usage.ru_utime + usage.ru_stime
    return dict(wall_ms=wall*1000, cpu_ms=cpu*1000, other_cpus=(after-before-cpu)/wall,
                instructions=count, worker="job used " in log, sha256=digest(out))


def measure(args, work):
    env = dict(os.environ, GOOSEW_DAEMON="0", GOOSEW_JOB_TRACE="1",
               GOOSEW_WTIME_AOT_LIB=str(args.library))
    for name in ("GOOSEW_AOT_WORKER", "WTIME_AOT_BIN", "WTIME_AOT_TIMINGS"):
        env.pop(name, None)
    files = dict(before=args.before, after=args.after, library=args.library)
    data = dict(sha256={k: digest(v) for k, v in files.items()}, cases={})
    for name in ("sieve", "sudoku", "maze", "vm", "chain100", "chain1000", "chain4000", "selfhost"):
        full = name == "selfhost"
        if full:
            flags, cwd = FLAGS, args.frozen
        else:
            src = ROOT / "examples" / (name + ".goose")
            if name.startswith("chain"):
                src = work / (name + ".goose")
                src.write_text(chain(int(name[5:])))
            flags, cwd = [src, "--stdlib", "stdlib", "-O2"], ROOT
        rows = []
        expected = ELF if full else None
        for i in range(8 if full else 16):
            pair = {}
            for key in ("before", "after")[::(-1 if i % 2 else 1)]:
                row = build(files[key], flags, cwd, work / "out", env)
                expected = expected or row["sha256"]
                if row["sha256"] != expected or row["worker"] != (full or key == "before"):
                    raise RuntimeError(name, key, row)
                pair[key] = row
            rows.append(pair)
        data["cases"][name] = rows
        args.output.write_text(json.dumps(data, indent=2) + "\n")
        print(name, *(round(median(r[k]["wall_ms"] for r in rows), 2)
                      for k in ("before", "after")), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "after", "library", "frozen", "output"):
        cli.add_argument(key, type=lambda s: Path(s).resolve())
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as work:
        measure(args, Path(work))
