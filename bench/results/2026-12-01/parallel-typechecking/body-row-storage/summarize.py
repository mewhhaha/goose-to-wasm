"""Summarize private-row traffic, cold times, and matched reference times."""
from collections import defaultdict
import argparse
import gzip
import json
from pathlib import Path
import runpy
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
experiment = Path(__file__).resolve().parents[1]
estimate = runpy.run_path(str(experiment / "batched-replay/batch-evaluate.py"))["estimate"]

report = json.loads(args.report.read_text())
arms = defaultdict(dict)
for result in report["rows"]:
    if result["round"] < 0:
        continue
    assert result["success"], result
    arm = arms[result["arm"]]
    assert result["round"] not in arm
    arm[result["round"]] = {"wall_ms": result["wall_ns"] / 1e6}

row = None
with gzip.open(args.report.with_suffix(".log.gz"), "rt") as trace:
    for line in trace:
        fields = line.split()
        if not fields:
            continue
        tag, *values = fields
        if tag == "RUN":
            arm, _, _, index = values
            row = arms[arm].get(int(index))
        elif row is not None and tag in ("LIVE_BODY_ROWS_FLUSH", "LIVE_BODY_ROWS_PACK"):
            kind = "flush" if tag.endswith("FLUSH") else "pack"
            slots, changed, elapsed = map(int, values)
            row.setdefault(kind, []).append((slots, changed, elapsed / 1e6))
        elif row is not None and tag == "LIVE_HYBRID_COPIED":
            row["copied_pages"] = int(values[0])

summary = {}
for arm, rounds in arms.items():
    samples = list(rounds.values())
    result = summary[arm] = {"wall_median_ms": median(item["wall_ms"] for item in samples)}
    if "copied_pages" in samples[0]:
        result["copied_pages"] = median(item["copied_pages"] for item in samples)
    for kind in ("pack", "flush"):
        if kind in samples[0]:
            data = [point for item in samples for point in item[kind]]
            result[kind] = dict(zip(("slots", "changed", "ms"),
                                    (median(values) for values in zip(*data))))
    result["paired"] = {}
    for reference in ("ordinary", "install", "reference-ordinary", "reference-install"):
        if reference == arm or reference not in arms:
            continue
        baseline = arms[reference]
        assert baseline.keys() == rounds.keys()
        result["paired"][reference] = estimate(
            [(row["wall_ms"] - baseline[index]["wall_ms"]) * 1e6
             for index, row in rounds.items()])

args.output.write_text(json.dumps(summary, indent=2) + "\n")
