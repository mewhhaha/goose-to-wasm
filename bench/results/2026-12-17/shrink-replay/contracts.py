"""Compare lifetime state, Wasm output and diagnostics on shrink cases."""

import hashlib
import json
import os
import re
import subprocess as sp
import sys
from collections import Counter
from pathlib import Path

root = Path(sys.argv[1]).resolve()
upstream = Path(sys.argv[2]).resolve()
here = Path(__file__).resolve().parent
drivers = {k: root / f"trace-{k}" / "dev" for k in ("base", "version", "work")}
cases = sorted(
    p
    for p in Path("tests/fixtures/contracts").rglob("*.goose")
    if re.search(
        rb"shrink|resize|pop\(|remove\(|reusable|clear\(|>\.\.<", p.read_bytes()
    )
)
focused = sorted(here.relative_to(Path.cwd()).joinpath("cases").glob("*.goose"))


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
        capture_output=True,
        check=False,
        env=dict(os.environ, GOOSEW_DAEMON="0"),
        timeout=45,
    )
    if job.returncode not in (0, 1) or not job.returncode and not out.exists():
        raise ValueError((driver, path, job.returncode, job.stderr[-500:]))
    labels = (b"STATE ", b"LIFEFP ", b"CHANGE ", b"REPLAY ")
    lines = job.stderr.splitlines()
    diag = b"\n".join(l for l in lines if not l.startswith(labels))
    state = [l for l in lines if l.startswith(labels[:3])]
    metrics = Counter()
    for line in lines:
        if line.startswith(b"REPLAY validated "):
            metrics.update(
                {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line.decode())}
            )
    if metrics["bad"]:
        raise ValueError((path, metrics))
    return {
        "status": job.returncode,
        "diag": digest(job.stdout + diag),
        "state": digest(b"\n".join(state)),
        "state_lines": len(state),
        "wasm": digest(out.read_bytes()) if out.exists() else None,
    }, metrics


summary = Counter()
results = []
for path in cases + focused:
    rows = {k: check(exe, path) for k, exe in drivers.items()}
    row = rows["base"][0]
    for k, (other, metrics) in rows.items():
        if row != other:
            raise ValueError((path, k, row, other))
    summary["accepted" if row["status"] == 0 else "rejected"] += 1
    summary["with_state"] += int(row["state_lines"] > 0)
    summary["replayed"] += int(rows["base"][1]["plain"] > 0)
    summary["new_fast"] += int(rows["version"][1]["hits"] > rows["base"][1]["hits"])
    summary["cached"] += int(rows["work"][1]["types"] > 0)
    result = {
        "path": str(path),
        "sha256": digest(path.read_bytes()),
        "common": row,
        "counts": {k: r[1] for k, r in rows.items()},
    }
    if path in focused:
        ref = sp.run(
            [upstream, "check", path, "--stdlib", "stdlib"],
            capture_output=True,
            check=False,
            timeout=45,
        )
        assert ref.returncode == row["status"]
        if ref.returncode:
            assert b"shrink" in ref.stderr and b"kept" in ref.stderr
        result["upstream"] = ref.returncode
        print(path, ref.returncode, rows["work"][1])
    results.append(result)
print(summary)
(root / "contracts.json").write_text(
    json.dumps(
        {
            "summary": summary,
            "upstream": digest(upstream.read_bytes()),
            "cases": results,
        },
        indent=1,
    )
    + "\n"
)
