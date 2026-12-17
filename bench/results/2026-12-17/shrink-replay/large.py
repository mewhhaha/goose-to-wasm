"""Exercise the ordinary size gate with optimized, uninstrumented compilers."""

import hashlib
import json
import os
import subprocess as sp
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root, base = (Path(a).resolve() for a in sys.argv[1:3])
tools = [base, root / "version/candidate", root / "work/candidate"]
cases = {}
for src in sorted((here / "cases").glob("*.goose")):
    text = (
        src.read_text()
        + "\n"
        + "".join(
            f"fn pad{i}(n: i64) -> i64 {{ return n + {i}; }}\n" for i in range(5000)
        )
    )
    path = root / "fixture" / "large.goose"
    path.write_text(text)
    rows = []
    for driver in tools:
        out = path.with_suffix(".wasm")
        out.unlink(missing_ok=True)
        run = sp.run(
            [
                driver,
                path.name,
                "--stdlib",
                "stdlib",
                "-O2",
                "--target",
                "wasm-direct",
                "--wasm-memory64",
                "--wasm-max-pages",
                "4194304",
                "--jobs",
                "auto",
                "-o",
                out.name,
            ],
            cwd=path.parent,
            env=dict(os.environ, GOOSEW_DAEMON="0"),
            check=False,
            capture_output=True,
            timeout=60,
        )
        rejected = "borrow" in src.name or src.name == "invalid.goose"
        assert run.returncode == int(rejected) and out.exists() != rejected
        if rejected:
            assert b"shrink" in run.stderr and b"kept" in run.stderr
        rows.append(
            (
                run.returncode,
                run.stdout,
                run.stderr,
                hashlib.sha256(out.read_bytes()).hexdigest() if out.exists() else None,
            )
        )
    assert rows[0] == rows[1] == rows[2], src
    cases[src.name] = {
        "source": hashlib.sha256(path.read_bytes()).hexdigest(),
        "status": rows[0][0],
        "diagnostic": rows[0][2].decode().splitlines()[:1],
        "wasm": rows[0][3],
    }
(root / "large.json").write_text(json.dumps(cases, indent=2) + "\n")
