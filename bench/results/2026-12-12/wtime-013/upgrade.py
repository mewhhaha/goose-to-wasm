"""Verify that cached code is replaced on a wtime upgrade and reused afterward."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[4]
old, new, output = (Path(s).resolve() for s in sys.argv[1:])
env = dict(os.environ, GOOSEW_DAEMON="0")
env.pop("WTIME_AOT_BIN", None)
sample = root / "examples/squares.goose"
flags = [sample, "--stdlib", root / "stdlib", "-O2"]
with tempfile.TemporaryDirectory() as work:
    cwd = Path(work)
    subprocess.run(
        [new / "goosew", *flags, "-o", "squares.wasm"], cwd=cwd, env=env, check=True
    )
    records = []
    times = []
    for base in (old, new, new):
        env["GOOSEW_WTIME_AOT_LIB"] = str(base / "libgoose_wtime_aot.so")
        text = subprocess.check_output(
            [base / "runner", "--cache", "prepared", "squares.wasm"], cwd=cwd, env=env
        )
        stamp = (cwd / "prepared.stamp").read_text().strip()
        subprocess.run(
            [
                base / "goosew",
                *flags,
                "--target",
                "aot-x64",
                "--cache-dir",
                "out",
                "-o",
                "squares",
            ],
            cwd=cwd,
            env=env,
            check=True,
        )
        if subprocess.check_output([cwd / "squares"], cwd=cwd, env=env) != text:
            raise RuntimeError("Host and standalone executable disagree")
        keys = sorted(f.name for f in (cwd / "out/aot-elf").glob("*.bin"))
        records.append({"stamp": stamp, "keys": keys, "stdout": text.decode()})
        times.append(
            [
                (cwd / "prepared").stat().st_mtime_ns,
                *[(cwd / "out/aot-elf" / k).stat().st_mtime_ns for k in keys],
            ]
        )
    a, b, c = records
    assert a["stdout"] == b["stdout"] and a["stdout"]
    assert a["stamp"] != b["stamp"] and b == c and times[1] == times[2]
    assert (
        len(a["keys"]) == 1 and len(b["keys"]) == 2 and set(a["keys"]) < set(b["keys"])
    )
    output.write_text(json.dumps(records, indent=2) + "\n")
