"""Look for intervals comparable to the earlier two-way Linux experiment."""
import json
from pathlib import Path
import sys
import time

from measure_jobs import busy, run

root = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2])
report = dict(max_other=12, max_delta=1, precheck=[], pairs=[], excluded=[])
deadline = time.monotonic() + 90
while len(report["pairs"]) < 8 and time.monotonic() < deadline:
    start, before = time.monotonic(), busy()
    time.sleep(1)
    load = (busy()-before)/(time.monotonic()-start)
    report["precheck"].append(load)
    if load <= report["max_other"] + 1:
        modes = ["stock", "new"]
        if len(report["pairs"]) % 2:
            modes.reverse()
        rows = [run(root, mode, False) for mode in modes]
        a, b = [v["other_cpus"] for v in rows]
        ok = max(a,b) <= report["max_other"] and abs(a-b) <= report["max_delta"]
        report["pairs" if ok else "excluded"].append(rows)
        print(len(report["pairs"]), ok, *(round(r["wall"], 3) for r in rows), flush=True)
    output.write_text(json.dumps(report, indent=2)+"\n")
