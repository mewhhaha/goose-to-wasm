"""Summarize paired adoption times and the early input and output page work."""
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
args = parser.parse_args()
experiment = Path(__file__).resolve().parents[1]
estimate = runpy.run_path(str(experiment / "batched-replay/batch-evaluate.py"))["estimate"]
report = json.loads(args.report.read_text())
arms = defaultdict(dict)
for result in report["rows"]:
    if result["round"] < 0:
        continue
    assert result["success"], result
    key = result["round"]
    arm = arms[result["arm"]]
    assert key not in arm
    arm[key] = {field.removesuffix("_ns") + "_ms": result[field] / 1e6
                for field in ("wall_ns", "parse_ns", "pure_check_ns", "lifetime_ns",
                              "optimize_ns", "backend_ns") if field in result}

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
        elif row is None:
            continue
        elif tag == "LIVE_ADOPTION_PREP":
            index, inputs, outputs, errors, prep, wait = map(int, values)
            row.update({f"prep{index}.{key}": value for key, value in
                        (("input_pages", inputs), ("output_pages", outputs), ("errors", errors),
                         ("prepare_ms", prep / 1e6), ("wait_ms", wait / 1e6))})
        elif tag == "LIVE_CHECKPOINT_SPAN":
            name, elapsed, user, kernel, faults = values
            row[f"{name}_ms"] = int(elapsed) / 1e6
            row[f"{name}_kernel_ms"] = int(kernel) / 1e6
            row[f"{name}_faults"] = int(faults)
        elif tag == "NATIVE_PACKET":
            index = 1 if "lead0_ms" in row else 0
            row[f"lead{index}_ms"] = -int(values[-1]) / 1e6
        elif tag == "NATIVE_OWNERSHIP":
            index = 1 if "match0_ms" in row else 0
            row[f"match{index}_ms"] = int(values[-4]) / 1e6
            row[f"map{index}_ms"] = int(values[-3]) / 1e6
    for rounds in arms.values():
        for row in rounds.values():
            if "prefix_ms" in row:
                row["through_return_ms"] = row["prefix_ms"] + row["join_ms"]

summary = {}
for arm, rounds in arms.items():
    samples = list(rounds.values())
    fields = set.intersection(*(set(row) for row in samples))
    result = summary[arm] = {"medians": {key: median(row[key] for row in samples)
                                         for key in sorted(fields)}, "paired": {}}
    for control in ("reference-ordinary", "reference-install", "ordinary", "install", "adopt-combined"):
        if control == arm or control not in arms:
            continue
        baseline = arms[control]
        assert baseline.keys() == rounds.keys()
        common = fields & set.intersection(*(set(row) for row in baseline.values()))
        result["paired"][control] = {
            field: estimate([(row[field] - baseline[index][field]) * 1e6 for index, row in rounds.items()])
            for field in sorted(common) if field.endswith("_ms")
        }
args.output.write_text(json.dumps(summary, indent=2) + "\n")
