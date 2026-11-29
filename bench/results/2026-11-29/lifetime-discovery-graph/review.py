"""Summarize the profile cohorts with their measured median exclusive times."""
import json
from pathlib import Path
import statistics
import sys

d = Path(sys.argv[1])
def median(rows, key):
    return statistics.median(row[key] for row in rows)
for p in sorted(d.glob("*.json")):
    data = json.loads(p.read_text())
    if "load_end" not in data:
        continue
    print(p.stem)
    rows = [row for row in data["rows"] if row["revision"]]
    modes = sorted({row["mode"] for row in rows})
    for mode in modes:
        selected = [row for row in rows if row["mode"] == mode]
        print(f"  {mode}", {k: round(median(selected, k), 2) for k in ("wall_ms", "cpu_ms", "lifetime_ms")})
        for stage in ("attribution", "certificate_blockers"):
            if stage not in selected[0]:
                continue
            total = median([{"elapsed": sum(v["time_ns"] for v in row[stage].values())}
                            for row in selected], "elapsed")
            print(f"    {stage} {total / 1e6:.2f}ms")
            for key in sorted(selected[0][stage], key=lambda k: -selected[0][stage][k]["time_ns"]):
                cohort = [row[stage][key] for row in selected]
                ns = median(cohort, "time_ns")
                unchanged_ns = median(cohort, "unchanged_ns")
                print(f"      {key}   {median(cohort, 'count')}    {ns/1e6:.2f} ms    "
                      f"{unchanged_ns/1e6:.2f} ms unchanged")
    if "fast" in modes and "control" in modes:
        control = {row["revision"]: row for row in rows if row["mode"] == "control"}
        candidate = [row for row in rows if row["mode"] == "fast"]
        paired = {
            k: round(median([{"delta": row[k] - control[row["revision"]][k]} for row in candidate], "delta"), 2)
            for k in ("wall_ms", "cpu_ms", "lifetime_ms")
        }
        print("    paired delta from control", paired)
