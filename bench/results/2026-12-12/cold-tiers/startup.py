"""Charge a fresh VM for loading the worker compiler and printing its help."""

import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "stage-speed"))
from measure import instructions, digest

d = Path(sys.argv[1]).resolve()
results = []
hosts = ["stock", "verified"]
reference = None
for i in range(4):
    for name in hosts[:: 1 if i % 2 == 0 else -1]:
        cmd = [
            d / name,
            "--memory-limit-mib",
            "262144",
            "--threads",
            "8",
            d / "base.wasm",
            "--",
            "--help",
        ]
        fd = instructions()
        p = subprocess.run(
            cmd,
            capture_output=True,
            check=True,
            env=dict(os.environ, WTIME_AOT_TIMINGS="1"),
        )
        (count,) = struct.unpack("Q", os.read(fd, 8))
        os.close(fd)
        if reference is None:
            reference = p.stdout
        assert p.stdout == reference and b"Usage" in reference
        results.append(
            dict(
                host=name,
                sha256=digest(d / name),
                instructions=count,
                stdout=hashlib.sha256(reference).hexdigest(),
                stages=p.stderr.decode().strip(),
            )
        )
print(json.dumps(results, indent=2))
