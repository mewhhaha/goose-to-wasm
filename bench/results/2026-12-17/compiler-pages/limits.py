"""Measure peak memory on frozen inputs with and without huge pages."""

import ctypes
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

args = [
    "selfhost/main.goose",
    "--stdlib",
    "stdlib",
    "-O2",
    "--wasm-memory64",
    "--wasm-max-pages",
    "4194304",
    "--target",
    "wasm-direct",
    "--jobs",
    "auto",
    "-o",
    "result.wasm",
]
mode, exe = sys.argv[1:]
if mode == "disabled":
    os.environ["GOOSEW_HUGE_PAGES"] = "0"
if mode == "prctl":
    assert ctypes.CDLL(None).prctl(41, 1, 0, 0, 0) == 0
if mode == "limited":
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip()[4:]
    assert int((group / "memory.max").read_text()) == 768 * (1 << 20)
out = Path("result.wasm")
for i in range(3):
    out.unlink(missing_ok=True)
    p = subprocess.Popen([exe, *args])
    _, status, r = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    assert p.returncode == 0
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    assert sha == "5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f"
    print(
        json.dumps(
            dict(
                mode=mode,
                run=i + 1,
                minor=r.ru_minflt,
                peak_kib=r.ru_maxrss,
                sha256=sha,
                compiler=hashlib.sha256(Path(exe).read_bytes()).hexdigest(),
            )
        )
    )
out.unlink()
