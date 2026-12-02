#!/usr/bin/env python3
"""Verify the sorted specialization handoff and summarize matched timings."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def load(path):
    return json.loads(path.read_bytes())


def runs(path):
    traces = defaultdict(list)
    with gzip.open(path.with_suffix(".log.gz"), "rt") as stream:
        for line in stream:
            if line.startswith("RUN "):
                _, arm, jobs, kind, index = line.split()
                key = arm, int(jobs), kind, int(index)
                assert key not in traces, key
            traces[key].append(line.rstrip("\n"))
    report = load(path)
    for row in report["rows"]:
        key = row["arm"], row["jobs"], row["kind"], row["round"]
        yield report["expected"], row, traces.pop(key)
    assert not traces, traces.keys()


accepted = [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]]
projection = "LIVE_DISPATCH_SORT_PAIR 1819 1779 1779 1303724 1300615 4210 4210"
reuse = "LIVE_EFFECT_RECEIPT_APPLY 774401 1329993 769 118 2 2"


def check_install(expected, row, trace):
    assert row["success"] and row["returncode"] == 0, row
    assert row["output"] == expected[row["kind"]] and row["warnings"] == expected["warnings"], row
    ordinary = row["arm"] == "ordinary"
    assert row["compile_installed"] != ordinary, row
    assert row["checkpoints"] == ([] if ordinary else accepted), row
    if ordinary:
        return
    assert len(row["packets"]) == 4 and trace.count(projection) == 1, row
    assert trace.count("LIVE_PREP_SPEC_COUNT 3013 3327") == 1, row
    assert sum(line.startswith("LIVE_PREP_SORT_DOMAIN ") and line.endswith(" 1")
               for line in trace) == 14, row
    if row["arm"] in ("install", "install-returns", "install-returns-pack"):
        assert trace.count(reuse) == 1, row


def verify_audit(path):
    (_, row, trace), = runs(path)
    assert row["returncode"] == -6 and row["audits"] == [[33, 2]], row
    assert row["compile_installed"] and row["checkpoints"] == accepted[:2], row
    assert trace.count(projection) == trace.count(reuse) == 1
    assert trace.count("LIVE_PREP_SPEC_COUNT 3013 3327") == 1
    assert "LIVE_PREP_NODE_DIFF 0 -1 -1 1607143 1607143 0 0 0 0 0 0 0 0 0 0 0 0 0 0" in trace
    assert "LIVE_PREP_SYMBOL_LENGTH 108935 113751 113751 -1" in trace
    mismatches = [line.split()[1] for line in trace
                  if line.startswith(("LIVE_STATE_LENGTH ", "LIVE_STATE_DIFF "))]
    assert mismatches == ["31", "47"], mismatches
    assert "LIVE_PREP_INDEX 47 0 0 0 1605446 1605446" in trace
    return dict(result=row, differing_tables=mismatches)


def timings(path, paired_stats):
    groups = defaultdict(dict)
    for expected, row, trace in runs(path):
        check_install(expected, row, trace)
        arm, index = row["arm"], row["round"]
        assert index >= 0 and index not in groups[arm], row
        record = {"wall_ms": row["wall_ns"] / 1e6}
        for phase in ("parse", "pure_check", "lifetime", "optimize", "backend"):
            key = phase + "_ns"
            if key in row:
                record[phase + "_ms"] = row[key] / 1e6
        if row["packets"]:
            packet = row["packets"][-1]
            record.update(worker_check_ms=packet[6] / 1e6, pack_ms=packet[7] / 1e6,
                          packet_delay_ms=packet[8] / 1e6, packet_bytes=packet[0])
        # In the ordered phase reference, this interval is the serial body.
        # In the worker arms it measures demand through adoption.
        joins = [int(line.split()[2]) / 1e6 for line in trace
                 if line.startswith("LIVE_CHECKPOINT_SPAN join ")]
        if joins:
            record["prepare_join_ms"] = joins[-1]
            if row["packets"]:
                record["prepare_after_packet_ms"] = joins[-1] - max(0, record["packet_delay_ms"])
        groups[arm][index] = record
    out = {}
    for arm, by_round in groups.items():
        fields = next(iter(by_round.values())).keys()
        out[arm] = {"rounds": len(by_round), "medians": {
            field: round(median(row[field] for row in by_round.values()), 3)
            for field in fields
        }}
        for ref in ("ordinary", "install-returns"):
            if ref == arm or ref not in groups:
                continue
            assert groups[ref].keys() == by_round.keys()
            out[arm]["vs_" + ref] = {
                field: paired_stats([row[field] - groups[ref][i][field]
                                     for i, row in by_round.items()])
                for field in fields & next(iter(groups[ref].values())).keys() if field.endswith("_ms")
            }
    return out


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("logs", type=Path)
parser.add_argument("helper", type=Path)
args = parser.parse_args()
paired_stats = runpy.run_path(str(args.helper))["paired_stats"]
proof = []
for jobs in (1, 4, 8):
    for kind in ("ir", "wasm"):
        (expected, row, trace), = runs(args.logs / f"sort-verified-{jobs}-{kind}.json")
        check_install(expected, row, trace)
        proof.append(row)
assert len(proof) == 6
print(json.dumps({
    "proof": proof,
    "ordered_audit": verify_audit(args.logs / "sort-shadow.json"),
    "cold": timings(args.logs / "sort-pairs-verified.json", paired_stats),
    "phase": timings(args.logs / "sort-phase.json", paired_stats),
    "split_pack_cold": timings(args.logs / "sort-pack-cold.json", paired_stats),
}, indent=2, sort_keys=True))
