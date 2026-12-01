#!/usr/bin/env python3
"""Compare the earlier and later checkpoint launches in matched rounds."""
from collections import defaultdict
import json
from pathlib import Path
import random
from statistics import median


def paired_interval(deltas):
    rng = random.Random(127)
    medians = sorted(median(rng.choices(deltas, k=len(deltas))) for _ in range(10_000))
    return medians[250], medians[9749]


def comparison(rows):
    by_arm = defaultdict(dict)
    for row in rows:
        assert row["success"]
        by_arm[row["arm"]][row["round"]] = row
    ordinary = by_arm.pop("ordinary")
    output = {"rounds": len(ordinary),
              "ordinary_wall_median_ms": round(median(r["wall_ns"] for r in ordinary.values()) / 1e6, 3)}
    for arm, runs in by_arm.items():
        assert runs.keys() == ordinary.keys()
        candidate = list(runs.values())
        results = output[arm] = {
            "wall_median_ms": round(median(r["wall_ns"] for r in candidate) / 1e6, 3),
            "packets": [
                {"check_ms": round(median(r["packets"][i][6] for r in candidate) / 1e6, 3),
                 "encode_ms": round(median(r["packets"][i][7] for r in candidate) / 1e6, 3),
                 "ready_vs_demand_ms": round(median(r["packets"][i][8] for r in candidate) / 1e6, 3)}
                for i in range(3)
            ],
        }
        for counter in ("wall_ns", "pure_check_ns", "lifetime_ns"):
            if counter not in candidate[0]:
                continue
            deltas = [(r[counter] - ordinary[k][counter]) / 1e6 for k, r in runs.items()]
            results[counter.removesuffix("_ns")] = {
                "paired_median_ms": round(median(deltas), 3),
                "paired_interval_ms": [round(x, 3) for x in paired_interval(deltas)],
                "wins": sum(x < 0 for x in deltas),
            }
    return output


root = Path(__file__).parent
print(json.dumps({
    series: comparison(json.loads((root / f"cohort-{series}.json").read_text())["rows"])
    for series in ("cold", "phases")
}, indent=2))
