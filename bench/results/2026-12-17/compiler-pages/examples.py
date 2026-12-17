"""Small program equivalence and peak RSS. Run in the source checkout."""

import hashlib
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

tools = dict(zip(("stable", "production"), sys.argv[1:], strict=True))
os.environ["GOOSEW_DAEMON"] = "0"
with tempfile.TemporaryDirectory() as work:
    out = Path(work) / "example.wasm"
    for source in sorted(Path("examples").glob("*.goose")):
        args = [
            source,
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
            out,
        ]
        reference = None
        peak = {k: [] for k in tools}
        for order in [list(tools), list(reversed(tools))] * 3:
            for name in order:
                out.unlink(missing_ok=True)
                with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                    p = subprocess.Popen([tools[name], *args], stdout=stdout, stderr=stderr)
                    _, status, usage = os.wait4(p.pid, 0)
                    p.returncode = os.waitstatus_to_exitcode(status)
                    stdout.seek(0)
                    stderr.seek(0)
                    result = (
                        p.returncode,
                        stdout.read(),
                        stderr.read(),
                        hashlib.sha256(out.read_bytes()).hexdigest() if out.exists() else None,
                    )
                    if reference is None:
                        reference = result
                    assert reference == result, (name, source)
                    peak[name].append(usage.ru_maxrss)
        print(
            json.dumps(
                dict(
                    program=str(source),
                    exit=reference[0],
                    wasm=reference[3],
                    peak_kib=peak,
                    median_mib={k: median(v) / 1024 for k, v in peak.items()},
                )
            )
        )
