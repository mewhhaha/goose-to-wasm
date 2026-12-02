#!/usr/bin/env python3
"""Verify cold output and report how much work leaves each ordered join."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def runs(report):
    traces = defaultdict(list)
    with gzip.open(report.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            if line.startswith("RUN "):
                _, arm, jobs, kind, index = line.split()
                key = arm, int(jobs), kind, int(index)
                assert key not in traces, key
            traces[key].append(line.rstrip("\n"))
    data = json.loads(report.read_bytes())
    for row in data["rows"]:
        key = row["arm"], row["jobs"], row["kind"], row["round"]
        yield data["expected"], row, traces.pop(key)
    assert not traces


accepted = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]]
prefix = "LIVE_SPEC_OWNER_PREFIX 1301828 1938"
explain = "LIVE_EFFECT_RECEIPT_APPLY 947325 549778 1 0 0 0"
lower = "LIVE_EFFECT_RECEIPT_APPLY 941758 546931 154 1 0 48"
open_plan = "LIVE_DISPATCH_PLAN "


def verified(expected, row, trace):
    assert row["success"] and row["returncode"] == 0, row
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"], row
    ordinary = row["arm"] == "ordinary"
    assert row["compile_installed"] != ordinary, row
    assert row["checkpoints"] == ([] if ordinary else accepted), row
    if ordinary:
        return
    assert len(row["packets"]) == 4, row
    assert trace.count(explain) <= 1 and trace.count(lower) <= 1
    assert trace.count("LIVE_PREP_SPEC_COUNT 3013 3327") == 1
    assert sum(line.startswith("LIVE_PREP_SORT_DOMAIN ") and line.endswith(" 1")
               for line in trace) == (0 if explain in trace and lower in trace else 14)


def summarize(path, paired_stats):
    groups = defaultdict(dict)
    for expected, row, trace in runs(path):
        verified(expected, row, trace)
        arm, index = row["arm"], row["round"]
        assert index >= 0 and index not in groups[arm]
        stats = {"wall_ms": row["wall_ns"] / 1e6}
        for phase in ("parse", "pure_check", "lifetime", "optimize", "backend"):
            key = phase + "_ns"
            if key in row:
                stats[phase + "_ms"] = row[key] / 1e6
        if row["packets"]:
            packet = row["packets"][-1]
            stats.update(
                packet_delay_ms=packet[8] / 1e6,
                packet_size=packet[0],
            )
            plan = [line.split()[1:] for line in trace if line.startswith(open_plan)]
            plan_expected = arm.endswith(("-plan", "-both"))
            assert len(plan) + trace.count("LIVE_DISPATCH_PLAN_LATE") == int(plan_expected)
            assert trace.count(prefix) == int(arm.endswith(("-prefix", "-prefix-full", "-both")))
            stats["plan_used"] = bool(plan)
            stats["lower_reused"] = lower in trace
            stats["explain_reused"] = explain in trace
            stats["plan"] = list(map(int, plan[0])) if plan else []
            joins = [int(line.split()[2]) / 1e6 for line in trace
                     if line.startswith(("LIVE_CHECKPOINT_SPAN join ", "LIVE_CHECKPOINT_SPAN first-join "))]
            assert len(joins) == 3, joins
            stats["compile_join_ms"], stats["open_join_ms"], stats["prepare_join_ms"] = joins
            parts = [int(line.split()[-1]) / 1e6 for line in trace
                     if line.startswith("LIVE_MERGE_PART ") and line.split()[2] == "spec_index"]
            if parts:
                assert len(parts) == 4
                stats["open_spec_index_ms"] = parts[1]
            ownership = [line.split()[1:] for line in trace if line.startswith("NATIVE_OWNERSHIP ")]
            assert len(ownership) == 4
            stats["prepare_matching_ms"] = int(ownership[-1][6]) / 1e6
            stats["prepare_domain_maps_ms"] = int(ownership[-1][7]) / 1e6
            (restore,) = [line.split()[1:] for line in trace if line.startswith("LIVE_PREP_HUGE_RESTORE ")]
            method, windows, rejected, elapsed = restore
            assert method == ("full" if arm.endswith("-prefix-full") else "seam")
            stats["restore_windows"] = int(windows)
            stats["restore_rejected"] = int(rejected)
            stats["restore_ms"] = int(elapsed) / 1e6
        groups[arm][index] = stats
    out = {}
    for mode, group in groups.items():
        fields = {k for k, v in next(iter(group.values())).items() if type(v) in (float, int)}
        plans = [row["plan"] for row in group.values() if row.get("plan_used")]
        out[mode] = {
            "rounds": len(group),
            "medians": {key: round(median(stats[key] for stats in group.values()), 3)
                        for key in fields},
            "plans": len(plans),
            "lower_reused": sum(r.get("lower_reused", False) for r in group.values()),
            "explain_reused": sum(r.get("explain_reused", False) for r in group.values()),
            "plan_ms": {name: round(median(plan[i] for plan in plans) / 1e6, 3)
                        for i, name in enumerate(("work", "wait", "lead"))} if plans else {},
        }
        for reference in ("ordinary", "install-explain", "install-explain-prefix"):
            if reference == mode or reference not in groups:
                continue
            assert group.keys() == groups[reference].keys()
            out[mode]["vs_" + reference] = {
                key: paired_stats([row[key] - groups[reference][i][key] for i, row in group.items()])
                for key in fields if key.endswith("_ms") and key in next(iter(groups[reference].values()))
            }
    return out


def mapping(path):
    results = defaultdict(list)
    for expected, row, trace in runs(path):
        verified(expected, row, trace)
        arm = row["arm"]
        cutoff = "serial-after" if arm == "ordinary" else "prepare-restored"
        regions = [line.split()[2:] for line in trace if line.startswith(f"LIVE_DATA_PAGES {cutoff} ")]
        pages = {int(kind): [int(size), int(rss), int(huge)] for kind, size, rss, huge in regions}
        assert pages[4][0] == 102857152
        results[arm].append({key: pages[key] for key in (4, 5, 10, 37, 46, 57)})
    return results


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("logs", type=Path)
parser.add_argument("helper", type=Path)
args = parser.parse_args()
paired = runpy.run_path(str(args.helper))["paired_stats"]
def outputs(marker):
    proof = []
    for jobs in (1, 4, 8):
        for kind in ("ir", "wasm"):
            (expected, row, trace), = runs(args.logs / f"{marker}-proof-{jobs}-{kind}.json")
            verified(expected, row, trace)
            assert trace.count(prefix) == trace.count(explain) == trace.count(lower) == 1
            assert sum(line.startswith(open_plan) for line in trace) + trace.count("LIVE_DISPATCH_PLAN_LATE") == int(
                marker == "planned" and jobs > 1
            )
            if marker == "recovery":
                assert sum(line.startswith("LIVE_PREP_HUGE_RESTORE full ") for line in trace) == 1
            proof.append(row)
    return proof


(_, audit, trace), = runs(args.logs / "planned-shadow.json")
assert audit["returncode"] == -6 and audit["checkpoints"] == accepted[:2]
assert audit["audits"] == [[33, 2]] and trace.count(prefix) == trace.count(explain) == trace.count(lower) == 1
assert sum(line.startswith(open_plan) for line in trace) == 1
assert "LIVE_PREP_SPEC_COUNT 3013 3327" in trace
assert "LIVE_PREP_NODE_DIFF 0 -1 -1 1607143 1607143 0 0 0 0 0 0 0 0 0 0 0 0 0 0" in trace
assert "LIVE_PREP_SYMBOL_LENGTH 108935 113751 113751 -1" in trace
assert [line.split()[1] for line in trace
        if line.startswith(("LIVE_STATE_LENGTH ", "LIVE_STATE_DIFF "))] == ["31", "47"]
assert "LIVE_PREP_INDEX 47 0 0 0 1605446 1605446" in trace
print(json.dumps({
    "proof": outputs("planned"),
    "recovery_proof": outputs("recovery"),
    "ordered": audit,
    "phase": summarize(args.logs / "planned-phase.json", paired),
    "cold": summarize(args.logs / "planned-cold.json", paired),
    "recovery_pages": mapping(args.logs / "recovery-pages.json"),
    "recovery_phase": summarize(args.logs / "recovery-phase.json", paired),
    "recovery_cold": summarize(args.logs / "recovery-cold.json", paired),
}, indent=2, sort_keys=True))
