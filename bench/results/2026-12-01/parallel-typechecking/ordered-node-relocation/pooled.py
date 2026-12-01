"""Combine paired cold differences from the two fixed PGO executables."""
import argparse
import json
from pathlib import Path
import runpy

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
parser.add_argument("reports", type=Path, nargs=2)
args = parser.parse_args()
experiment = Path(__file__).resolve().parents[1]
estimate = runpy.run_path(str(experiment / "batched-replay/batch-evaluate.py"))["estimate"]
reports = [json.loads(path.read_text()) for path in args.reports]
for field in ("compiler", "reference", "options", "affinity", "expected"):
    assert reports[0][field] == reports[1][field], field

summary = {}
for control in ("ordinary", "reference-ordinary"):
    differences = []
    for report in reports:
        assert report["plain_output"] and report["freeze"]
        arms = {}
        for row in report["rows"]:
            assert row["success"] and row["jobs"] == 8
            arms.setdefault(row["arm"], {})[row["round"]] = row["wall_ns"]
        candidate = arms["adopt-combined"]
        baseline = arms[control]
        assert candidate.keys() == baseline.keys()
        differences.extend(wall - baseline[index] for index, wall in candidate.items())
    summary[control] = estimate(differences)
args.output.write_text(json.dumps(summary, indent=2) + "\n")
