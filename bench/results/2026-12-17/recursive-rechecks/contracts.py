"""Compare recursive contracts, diagnostics and reachable structural state."""

import hashlib
import json
import os
import re
import subprocess as sp
import sys
from collections import Counter
from pathlib import Path

root = Path(sys.argv[1]).resolve()
drivers = {v: root / ("trace-" + v) / "dev" for v in ["base", "version", "work"]}
paths = sorted(
    p
    for p in Path("tests/fixtures/contracts").rglob("*.goose")
    if b"recursive fn " in p.read_bytes()
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(driver, path):
    out = root / "contract.wasm"
    out.unlink(missing_ok=True)
    job = sp.run(
        [
            driver,
            path,
            "--stdlib",
            "stdlib",
            "-O2",
            "--target",
            "wasm-direct",
            "--wasm-memory64",
            "--jobs",
            "1",
            "-o",
            out,
        ],
        check=False,
        capture_output=True,
        env=dict(os.environ, GOOSEW_DAEMON="0"),
        timeout=45,
    )
    if job.returncode not in (0, 1):
        raise RuntimeError((path, job.returncode, job.stderr[-500:]))
    trace = job.stderr.splitlines()
    diag = b"\n".join(
        line
        for line in trace
        if not line.startswith((b"STATE ", b"LIFEFP ", b"CHANGE "))
    )
    states = [l for l in trace if l.startswith(b"STATE ")]
    logical = [l for l in trace if l.startswith(b"LIFEFP discovered")]
    if not job.returncode and not out.exists():
        raise ValueError(path)
    return {
        "status": job.returncode,
        "output": digest(out.read_bytes()) if out.exists() else None,
        "diagnostic": digest(job.stdout + diag),
        "state": digest(b"\n".join(l.split(b" parents=")[0] for l in states)),
        "parents": digest(b"\n".join(states)),
        "bodies": sum(int(re.search(rb"bodies=(\d+)", l)[1]) for l in logical),
        "state_lines": len(states),
    }


stats = {v: Counter() for v in drivers}
cases = []
for i, path in enumerate(paths):
    rows = {v: check(driver, path) for v, driver in drivers.items()}
    for v, row in rows.items():
        stats[v]["matched_output"] += int(
            all(row[k] == rows["base"][k] for k in ("status", "output", "diagnostic"))
        )
        stats[v]["with_state"] += int(row["state_lines"] > 0)
        stats[v]["matched_state"] += int(row["state"] == rows["base"]["state"])
        stats[v]["including_parents"] += int(row["parents"] == rows["base"]["parents"])
        stats[v]["compiled"] += int(row["status"] == 0)
        stats[v]["fewer_bodies"] += int(row["bodies"] < rows["base"]["bodies"])
        stats[v]["bodies"] += row["bodies"]
    cases.append(
        {
            "path": str(path),
            "source": digest(path.read_bytes()),
            "baseline": rows["base"],
            "changes": {
                v: {k: val for k, val in row.items() if rows["base"][k] != val}
                for v, row in rows.items()
                if row != rows["base"]
            },
        }
    )
print(len(cases), stats)
(root / "contracts.json").write_text(
    json.dumps({"stats": stats, "cases": cases}, indent=1) + "\n"
)
