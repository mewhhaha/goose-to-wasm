#!/usr/bin/env python3
"""Summarize paired cold timing and the earlier specialization diagnostic."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import median


def paired(runs):
    rounds = defaultdict(dict)
    for row in runs:
        assert row["success"]
        rounds[row["round"]][row["arm"]] = row
    deltas = []
    ordinary = []
    installed = []
    deadline = []
    for group in rounds.values():
        reference = group["ordinary"]["wall_ns"] / 1e6
        candidate = group["install"]["wall_ns"] / 1e6
        ordinary.append(reference)
        installed.append(candidate)
        deltas.append(candidate - reference)
        deadline.append(group["install"]["packets"][2][-1] / 1e6)
    rng = random.Random(127)
    medians = sorted(median(rng.choices(deltas, k=len(deltas))) for _ in range(10_000))
    return {
        "pairs": len(deltas),
        "ordinary_wall_median_ms": round(median(ordinary), 2),
        "installed_wall_median_ms": round(median(installed), 2),
        "paired_delta_median_ms": round(median(deltas), 2),
        "paired_delta_interval_ms": [round(medians[i], 2) for i in (250, 9749)],
        "installed_wins": sum(delta < 0 for delta in deltas),
        "prepare_packet_to_demand_median_ms": round(median(deadline), 2),
    }


def specialization_probe(root):
    with gzip.open(root / "guarded-9721.log.gz", "rt") as log:
        children = [
            tuple(map(int, row.split()[1:]))
            for row in log
            if row.startswith("LIVE_PREP_SPEC_KEY ")
        ]
    with gzip.open(root / "token-audit-9721.log.gz", "rt") as log:
        tape = [
            tuple(map(int, row.split()[2:]))
            for row in log
            if row.startswith("LIVE_PREP_EVENT B ")
        ]
    exact = [row for row in children if row[-1] == 1]
    ids = {row[0] for row in exact}
    # The smallest recorded event containing all duplicate keys is the
    # already-instantiated enclosing body's check.
    body = min(
        (
            event
            for event in tape
            if event[2] == 1 and all(event[-2] <= id_ < event[-1] for id_ in ids)
        ),
        key=lambda event: event[-1] - event[-2],
    )
    first, end = body[-2:]
    return {
        "new_spec_rows": len(children),
        "duplicates_with_exact_prior_bindings": len(exact),
        "enclosing_worker_body": body[3],
        "rows_inside_that_body": sum(first <= row[0] < end for row in children),
        "body_specialization_span": [first, end],
    }


root = Path(__file__).parent
timings = {
    name: paired(json.loads((root / (name + ".json")).read_text())["rows"])
    for name in ("guarded-cold", "guarded-repeat")
}
print(json.dumps({"timings": timings, "spec_probe": specialization_probe(root)}, indent=2))
