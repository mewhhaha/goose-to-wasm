#!/usr/bin/env python3
"""Verify early-start proofs and pair readiness and timing records."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


transfer = runpy.run_path(str(Path(__file__).resolve().parent.parent / "late-cli-transfer/measure.py"))


def trace_fields(path):
    groups = []
    prefixes = {
        "LIVE_CLI_EARLY_FORK": "fork", "LIVE_CLI_SCRATCH_DISCARD": "scratch",
        "LIVE_CLI_UNAVAILABLE": "unavailable", "LIVE_CLI_REAP": "reap",
        "LIVE_CLI_EARLY_CHILD_FAILED": "failure",
        "LIVE_PREP_INPUT_SPAN": "prepare_input", "NATIVE_PACKET": "native_packet",
    }
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            words = line.split()
            if not words:
                continue
            tag, *parts = words
            if tag == "RUN":
                groups.append({})
            elif tag in prefixes:
                group = groups[-1]
                key = prefixes[tag]
                if key in ("prepare_input", "native_packet"):
                    group.setdefault(key, []).append(parts)
                else:
                    assert key not in group, (path, tag)
                    group[key] = parts
    return groups


def checked_report(path):
    data = transfer["measure"](path)
    rows = data["runs"]
    observations = transfer["trace_rows"](path)
    for row, trace, bodies in zip(rows, trace_fields(path), observations, strict=True):
        assert "failure" not in trace, (path, row)
        if "lead_ms" in row:
            # The prior fixture reports ready minus demand. Here a positive
            # value means that the staged packet was ready before demand.
            row["ready_before_demand_ms"] = -row.pop("lead_ms")
        if "fork" in trace:
            begin, end = map(int, trace["fork"])
            row["fork_and_pool_ms"] = transfer["milliseconds"](end - begin)
            assert list(map(int, trace["reap"]))[:2] == [0, 0], (path, row)
        if "body_W" in bodies and row["round"] >= 0:
            assert len(trace["prepare_input"]) == 1 and len(trace["native_packet"]) == 4
            prepared = int(trace["prepare_input"][0][0]) + int(trace["native_packet"][-1][-3])
            if "fork" in trace:
                assert prepared >= begin and prepared - end < 1000000, (prepared, begin, end)
                prepared = begin
            worker_start = bodies["body_W"][0]
            coordinator_check = bodies["body_P"][0]
            stage = bodies["staged"][1] if "staged" in bodies else 0
            row["worker_start_after_prepare_ms"] = transfer["milliseconds"](worker_start - prepared)
            row["demand_after_prepare_ms"] = transfer["milliseconds"](coordinator_check - stage - prepared)
        if "scratch" in trace:
            counts = list(map(int, trace["scratch"]))
            assert counts == [23539, 646, 12], (path, row)
            row["scratch_rows"] = counts
            row["scratch_bytes"] = sum(count * width for count, width in zip(counts, [16, 25, 41], strict=True))
        if "unavailable" in trace:
            row["unavailable"] = trace["unavailable"]
    return rows


PHASES = ("worker_start_after_prepare_ms", "demand_after_prepare_ms")


def pairs(rows, first, second):
    lookup = {(r["arm"], r["round"]): r for r in rows}
    result = {}
    for metric in ("wall_ms", "pure_ms", "body_lead_ms", "worker_check_ms", *PHASES):
        gaps = []
        for row in rows:
            if row["arm"] != first:
                continue
            other = lookup[second, row["round"]]
            if metric in row and metric in other:
                gaps.append(row[metric] - other[metric])
        if gaps:
            result[metric] = {"paired_median": round(median(gaps), 6),
                              "lower_runs": sum(v < 0 for v in gaps),
                              "range": [round(min(gaps), 6), round(max(gaps), 6)]}
    return result


def timing(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["arm"]].append(row)
    assert all(len(group) == 9 for group in groups.values()), groups.keys()
    summary = {}
    metrics = ("wall_ms", "pure_ms", "worker_check_ms", "body_lead_ms", "fork_and_pool_ms", "ready_before_demand_ms", "stage_ms", *PHASES)
    for arm, runs in groups.items():
        summary[arm] = {"staged": sum(row.get("status") == "staged" for row in runs)}
        for key in metrics:
            measured = [row[key] for row in runs if key in row]
            if measured:
                summary[arm][key] = median(measured)
    comparisons = [("early", "transfer"), ("early", "checkpoints"), ("transfer", "checkpoints")]
    return {"medians": summary, "paired": {f"{a}_vs_{b}": pairs(rows, a, b) for a, b in comparisons}, "runs": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    result = {"timing": timing(checked_report(root / "cli-early-start.json"))}
    early = [checked_report(root / f"cli-early-proof-{jobs}.json")[0] for jobs in (1, 4, 8)]
    assert all(row["status"] == "exact" and row["changed"] == 22050 and row["appended"] == 29085
               and row["ready_before_demand_ms"] > 0 for row in early), early
    result["early_proofs"] = early
    rejected, = checked_report(root / "cli-early-reject.json")
    assert rejected["unavailable"] == ["type"] and rejected["status"] == "late", rejected
    result["rejection"] = rejected
    scratch = [checked_report(root / f"cli-scratch-{jobs}-{kind}.json")[0]
               for jobs in (1, 4, 8) for kind in ("ir", "wasm")]
    assert all(row["scratch_bytes"] == 393266 for row in scratch), scratch
    result["scratch_proofs"] = scratch
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
