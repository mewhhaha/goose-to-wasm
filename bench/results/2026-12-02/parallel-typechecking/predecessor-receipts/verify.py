#!/usr/bin/env python3
"""Verify ordered output and summarize the matched predecessor-receipt runs."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def runs(path):
    report = json.loads(path.read_bytes())
    logs = defaultdict(list)
    with gzip.open(path.with_suffix(".log.gz"), "rt") as trace:
        for line in trace:
            if line.startswith("RUN "):
                _, arm, jobs, kind, index = line.split()
                key = arm, int(jobs), kind, int(index)
                assert key not in logs
            logs[key].append(line.rstrip("\n"))
    for row in report["rows"]:
        key = row["arm"], row["jobs"], row["kind"], row["round"]
        yield report["expected"], row, logs.pop(key)
    assert not logs


checkpoints = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]]
lower = "LIVE_EFFECT_RECEIPT_APPLY 941758 546931 154 1 0 48"
project = "LIVE_EFFECT_RECEIPT_APPLY 774401 "
explain = "LIVE_EFFECT_RECEIPT_APPLY 947325 549778 1 0 0 0"


def verified(expected, row, trace):
    assert row["success"] and row["returncode"] == 0, row
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"], row
    ordinary = row["arm"] == "ordinary"
    assert row["compile_installed"] != ordinary
    assert row["checkpoints"] == ([] if ordinary else checkpoints), row
    if ordinary:
        return
    assert len(row["packets"]) == 4 and trace.count("LIVE_PREP_SPEC_COUNT 3013 3327") == 1
    explained = explain in trace
    if row["arm"] == "install-explain":
        assert explained and trace.count(lower) == 1
    assert sum(line.startswith("LIVE_PREP_SORT_DOMAIN ") and line.endswith(" 1")
               for line in trace) == (0 if explained else 14)
    if explained:
        assert trace.count(explain) == 1 and "LIVE_PREDECESSOR_VOID 549778 7059" in trace
    assert trace.count(lower) <= 1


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
                packet_bytes=packet[0],
                checking_ms=packet[6] / 1e6,
                encoding_ms=packet[7] / 1e6,
                arrival_ms=packet[8] / 1e6,
            )
        joins = [int(line.split()[2]) / 1e6 for line in trace
                 if line.startswith("LIVE_CHECKPOINT_SPAN join ")]
        if joins:
            stats["join_ms"] = joins[-1]
        stats["reused_tokens"] = [
            int(line.split()[1]) for line in trace if line.startswith("LIVE_EFFECT_RECEIPT_APPLY ")
        ]
        stats["wait"] = [
            list(map(int, line.split()[1:])) for line in trace if line.startswith("LIVE_PREDECESSOR_WAIT ")
        ]
        groups[arm][index] = stats
    out = {}
    references = ("ordinary", "install-returns-pack", "install-predecessor")
    for mode, group in groups.items():
        fields = {k for k, v in next(iter(group.values())).items() if type(v) in (float, int)}
        wait = [r for stats in group.values() for r in stats["wait"]]
        out[mode] = {
            "rounds": len(group),
            "medians": {key: round(median(stats[key] for stats in group.values()), 3)
                        for key in fields},
            "reused_tokens": dict(Counter(t for stats in group.values() for t in stats["reused_tokens"])),
            "waits": {"received": sum(status == 0 for status, _ in wait),
                      "timeouts": sum(status != 0 for status, _ in wait),
                      "median_ms": round(median(ns for _, ns in wait) / 1e6, 3) if wait else None},
        }
        for ref in references:
            if ref == mode or ref not in groups:
                continue
            assert group.keys() == groups[ref].keys()
            out[mode]["vs_" + ref] = {
                key: paired_stats([record[key] - groups[ref][i][key] for i, record in group.items()])
                for key in fields if key.endswith("_ms") and key in next(iter(groups[ref].values()))
            }
    return out


def verify_matrix(directory, variant, expect_project):
    proof = []
    for jobs in (1, 4, 8):
        for kind in ("ir", "wasm"):
            path = directory / f"{variant}-proof-{jobs}-{kind}.json"
            (expected, row, trace), = runs(path)
            verified(expected, row, trace)
            assert trace.count(lower) == 1
            if expect_project:
                assert sum(line.startswith(project) for line in trace) == 1
            else:
                assert not any(line.startswith("LIVE_PREDECESSOR_WAIT ") for line in trace)
            if variant == "inferred":
                assert trace.count(explain) == 1
            proof.append(row)
    return proof


def verify_audit(path, tables, exact_tables, expect_project=None):
    (_, audit, trace), = runs(path)
    assert audit["returncode"] == -6 and audit["checkpoints"] == checkpoints[:2]
    assert audit["audits"] == [[exact_tables, len(tables)]]
    assert trace.count(lower) == 1
    if expect_project is not None:
        assert sum(line.startswith(project) for line in trace) == int(expect_project)
    if path.stem == "inferred-shadow":
        assert trace.count(explain) == 1
    assert "LIVE_PREP_SPEC_COUNT 3013 3327" in trace
    assert "LIVE_PREP_NODE_DIFF 0 -1 -1 1607143 1607143 0 0 0 0 0 0 0 0 0 0 0 0 0 0" in trace
    assert "LIVE_PREP_SYMBOL_LENGTH 108935 113751 113751 -1" in trace
    assert "LIVE_PREP_INDEX 47 0 0 0 1605446 1605446" in trace
    if "44" in tables:
        assert "LIVE_PREP_INDEX 44 0 0 0 1491297 1491297" in trace
    assert [line.split()[1] for line in trace
            if line.startswith(("LIVE_STATE_LENGTH ", "LIVE_STATE_DIFF "))] == tables
    return dict(result=audit, differing_tables=tables)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("logs", type=Path)
parser.add_argument("helper", type=Path)
args = parser.parse_args()
paired_stats = runpy.run_path(str(args.helper))["paired_stats"]
print(json.dumps({
    "cold": summarize(args.logs / "advance-cold.json", paired_stats),
    "phase": summarize(args.logs / "advance-phase.json", paired_stats),
    "proof_wait": verify_matrix(args.logs, "advance", True),
    "proof_ready": verify_matrix(args.logs, "advance-ready", False),
    "ordered_wait": verify_audit(args.logs / "advance-shadow.json", ["31", "47"], 33, True),
    "ordered_ready": verify_audit(args.logs / "advance-ready-shadow.json", ["31", "44", "47"], 34, False),
    "explain_cold": summarize(args.logs / "inferred-cold.json", paired_stats),
    "explain_phase": summarize(args.logs / "inferred-phase.json", paired_stats),
    "proof_explain": verify_matrix(args.logs, "inferred", False),
    "ordered_explain": verify_audit(args.logs / "inferred-shadow.json", ["31", "47"], 33),
}, indent=2, sort_keys=True))
