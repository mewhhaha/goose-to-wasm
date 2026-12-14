"""Use the load thresholds of the prior worker comparison."""

import json
import sys
import time
from pathlib import Path

from stream_build import ELF, LIB, build, busy, digest

root = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2])
report = {
    "elf": ELF,
    "max_other": 12,
    "max_delta": 1,
    "precheck": [],
    "rounds": [],
    "excluded": [],
}
report["binaries"] = {
    str(path.relative_to(root)): digest(path)
    for folder in ("stock", "lab")
    for path in (root / folder / "goosew-aot-jobs", root / folder / LIB)
}
deadline = time.monotonic() + 90
while len(report["rounds"]) < 8 and time.monotonic() < deadline:
    start, before = time.monotonic(), busy()
    time.sleep(1)
    load = (busy() - before) / (time.monotonic() - start)
    report["precheck"].append(load)
    if load <= report["max_other"] + 1:
        modes = ["stock", "8s"]
        if len(report["rounds"]) % 2:
            modes.reverse()
        rows = {key: build(root, key) for key in modes}
        a, b = [v["other"] for v in rows.values()]
        ok = max(a, b) <= report["max_other"] and abs(a - b) <= report["max_delta"]
        report["rounds" if ok else "excluded"].append(rows)
        print(
            len(report["rounds"]),
            ok,
            *(round(r["wall"], 3) for r in rows.values()),
            flush=True,
        )
    output.write_text(json.dumps(report, indent=2) + "\n")
