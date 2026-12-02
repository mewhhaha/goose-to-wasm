#!/usr/bin/env python3
"""Verify installed outputs and measure seam work separately from cold builds."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from random import Random
from statistics import median


MERGE_PARTS = {"ownership": "ownership_ms", "handoff": "packet_mapping_ms",
               "node_apply": "node_projection_ms", "close": "packet_close_ms"}


def load(report_path):
    report = json.loads(report_path.read_text())
    timed = []
    with gzip.open(report_path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "RUN":
                timed.append({"run": parts[1:]})
            elif parts[0] == "LIVE_PREP_HUGE_RESTORE":
                mode, restored, rejected, elapsed = parts[1:]
                assert mode == "seam", line
                timed[-1].update(restored=int(restored), rejected=int(rejected), seam_ms=int(elapsed) / 1e6)
            elif parts[0] == "LIVE_PREP_SEAM_OVERLAP":
                helpers, cleanup, wait = map(int, parts[1:])
                timed[-1].update(helpers=helpers, cleanup_ms=cleanup / 1e6, seam_wait_ms=wait / 1e6)
            elif parts[:2] == ["LIVE_CHECKPOINT_SPAN", "join"]:
                timed[-1]["join_ms"] = int(parts[2]) / 1e6  # Final of the recorded joins.
            elif parts[0] == "LIVE_PACKET_DISPOSE":
                timed[-1]["disposals"] = timed[-1].get("disposals", 0) + 1
            elif parts[0] == "LIVE_DISPATCH_PLAN":
                timed[-1]["early_choices"] = True
            elif parts[:2] == ["LIVE_MERGE_PART", "1"] and parts[2] in MERGE_PARTS:
                # The last stage-one call is the terminal prepare checkpoint.
                timed[-1][MERGE_PARTS[parts[2]]] = int(parts[4]) / 1e6

    rows = []
    for row, trace in zip(report["rows"], timed, strict=True):
        arm, kind, jobs, index = row["arm"], row["kind"], row["jobs"], row["round"]
        assert trace.pop("run") == [arm, str(jobs), kind, str(index)]
        assert row["success"] and row["returncode"] == 0, (report_path, row)
        assert row["output"] == report["expected"][kind], row
        assert row["warnings"] == report["expected"]["warnings"], row
        parallel = arm.startswith("install")
        expected = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]] if parallel else []
        assert row["checkpoints"] == expected and row["compile_installed"] == parallel, row
        assert len(row["packets"]) == (4 if parallel else 0), row
        if parallel and not arm.endswith("-no-seam"):
            assert trace["restored"] + trace["rejected"] == 6, trace
        else:
            assert "restored" not in trace, trace
        expected_helpers = 0
        if arm.endswith(("-one-lane", "-combined")):
            expected_helpers = 1
        elif arm.endswith("-three-lanes"):
            expected_helpers = 3
        assert trace.get("helpers", 0) == (expected_helpers if jobs >= 4 else 0), trace
        if parallel:
            trace["ready_ms"] = row["packets"][-1][-1] / 1e6
        phase = {key.removesuffix("_ns") + "_ms": row[key] / 1e6
                 for key in ("wall_ns", "pure_check_ns", "lifetime_ns", "backend_ns") if key in row}
        rows.append({"arm": arm, "round": index, "jobs": jobs, "kind": kind} | phase | trace)
    return rows


def paired(before, after):
    differences = [b - a for a, b in zip(before, after, strict=True)]
    rng = Random(2602)
    samples = sorted(median(rng.choices(differences, k=len(differences))) for _ in range(5000))
    return {"median_ms": median(differences), "faster": sum(x < 0 for x in differences),
            "interval_ms": [samples[125], samples[4874]]}


def summary(rows):
    arms = defaultdict(list)
    for row in rows:
        arms[row["arm"]].append(row)
    results = {}
    keys = ("wall_ms", "pure_check_ms", "lifetime_ms", "backend_ms", "ready_ms", "join_ms",
            "seam_ms", "cleanup_ms", "seam_wait_ms", *MERGE_PARTS.values())
    for name, group in arms.items():
        values = {key: median(r[key] for r in group if key in r) for key in keys if any(key in r for r in group)}
        cmp = {}
        for reference in ("ordinary", "ordinary-reference", "install-cli-mirror"):
            if reference == name or reference not in arms:
                continue
            other = {(r["round"], r["jobs"], r["kind"]): r for r in arms[reference]}
            for key in keys:
                pairs = [(r, other[(r["round"], r["jobs"], r["kind"])]) for r in group]
                if all(key in a and key in b for a, b in pairs):
                    cmp.setdefault(reference, {})[key] = paired([b[key] for a, b in pairs], [a[key] for a, b in pairs])
        results[name] = {"rounds": len(group), "median": values, "paired": cmp,
                         "rejected_seams": sum(r.get("rejected", 0) for r in group),
                         "early_choice_plans": sum(r.get("early_choices", False) for r in group),
                         "disposals": sum(r.get("disposals", 0) for r in group)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({path.stem: summary(load(path)) for path in args.reports}, indent=2))
