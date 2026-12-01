"""Summarize node field storage and paired cold and checker-window comparisons."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--phase-summary", type=Path)
args = parser.parse_args()
experiment = Path(__file__).resolve().parents[1]
estimate = runpy.run_path(str(experiment / "batched-replay/batch-evaluate.py"))["estimate"]
report = json.loads(args.report.read_text())
phases = json.loads(args.phase_summary.read_text()) if args.phase_summary else None

rows = defaultdict(dict)
for result in report["rows"]:
    if result["round"] < 0:
        continue
    assert result["success"], result
    key = result["round"]
    arm = rows[result["arm"]]
    assert key not in arm
    arm[key] = {"wall_ms": result["wall_ns"] / 1e6}

row = None
with gzip.open(args.report.with_suffix(".log.gz"), "rt") as trace:
    for line in trace:
        fields = line.split()
        if not fields:
            continue
        tag, *values = fields
        if tag == "RUN":
            arm, _, _, index = values
            row = rows[arm].get(int(index))
        elif row is not None and tag == "LIVE_NODE_COLUMNS":
            worker, changed, full, projected = values
            row.setdefault(worker, []).append(tuple(map(int, (changed, full, projected))))
        elif row is not None and tag == "LIVE_HYBRID_COPIED":
            row["pages"] = int(values[0])
        elif row is not None and tag == "LIVE_CHECKPOINT_SPAN":
            name, elapsed, *_ = values
            if name in ("prefix", "join"):
                row[name] = int(elapsed) / 1e6
        elif row is not None and tag == "LIVE_PREFIX_PART":
            name, elapsed, user, kernel, faults = values
            if name == "to_open":
                row["to_open_kernel_ms"] = int(kernel) / 1e6

summary = {}
for arm, rounds in rows.items():
    samples = list(rounds.values())
    result = summary[arm] = {"wall_median_ms": median(item["wall_ms"] for item in samples)}
    if "pages" in samples[0]:
        result["copied_pages"] = median(item["pages"] for item in samples)
    for role, name in (("W", "worker"), ("P", "coordinator")):
        if role in samples[0]:
            data = [point for item in samples for point in item[role]]
            result[name] = dict(zip(("changed", "full_rows", "projected_for_owner"),
                                    (median(values) for values in zip(*data))))
    result["paired"] = {}
    for reference, baseline in rows.items():
        if reference == arm:
            continue
        assert baseline.keys() == rounds.keys()
        result["paired"][reference] = estimate(
            [(row["wall_ms"] - baseline[index]["wall_ms"]) * 1e6
             for index, row in rounds.items()])
        if "join" in samples[0] and "join" in next(iter(baseline.values())):
            changes = [(row["prefix"] + row["join"] -
                        baseline[index]["prefix"] - baseline[index]["join"]) * 1e6
                       for index, row in rounds.items()]
            result.setdefault("through_return_paired", {})[reference] = estimate(changes)
    if phases:
        result["phase_medians"] = {key: value for key, value in phases["medians"][arm].items()
                                   if key in ("snapshot.setup_ms", "through_return_ms",
                                              "prefix.to_open.system_ms", "prefix.to_open.wall_ms",
                                              "pure_check_ms", "packet.open.ready_ms",
                                              "packet.complete.ready_ms")}
args.output.write_text(json.dumps(summary, indent=2) + "\n")
