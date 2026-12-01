#!/usr/bin/env python3
"""Summarize the two root inputs and diagnostic wait versus packet lead."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runs", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()


def tokens(name, event):
    with gzip.open(args.runs / f"{name}.log.gz", "rt") as trace:
        return [line.split()[1:] for line in trace if line.startswith(event + " ")]


def root_events(name):
    fields = ("role", "stage", "event", "ns", "function", "target", "head",
              "length", "root_3116", "first_root")
    rows = []
    for row in tokens(name, "LIVE_PREP_ROOT"):
        if row[1] == "1":
            rows.append(dict(zip(fields, row[:1] + [1] + row[2:3] +
                                 list(map(int, row[3:])), strict=True)))
    return rows


trace = root_events("trace")
entry = next(e["ns"] for e in trace if e["role"] == "W" and
             e["event"] == "enter" and e["function"] == 1028544)
for e in trace:
    e["ms_from_worker_entry"] = (e.pop("ns") - entry) / 1e6

target = [e for e in trace if e["event"] == "write" and
          e["target"] in (-4827, 362357) and e["role"] in ("W", "P")]
symbol = root_events("cohorts")
start = next(e["ns"] for e in symbol if e["role"] == "W" and
             e["event"] == "enter" and e["function"] == 877958)
changes = {
    role: [e for e in symbol if e["role"] == role and
           e["event"] == "write" and e["target"] == -3322]
    for role in ("W", "P", "S")
}
root_orders = {role: [e["first_root"] for e in events]
               for role, events in changes.items()}
filtered = [root for root in root_orders["W"] if root not in root_orders["P"]]
assert filtered == root_orders["S"]

mismatches = tokens("cohorts", "LIVE_PREP_ROOT_COHORT")
writers = {
    str(e["target"]): e["function"]
    for e in symbol if e["role"] == "W" and e["event"] == "write"
}
result = {
    "root_3116_writes": target,
    "worker_body_877958_root_prefix_wait_ms":
        (changes["P"][-1]["ns"] - start) / 1e6,
    "symbol_3312_root_orders": root_orders,
    "mismatch_counts_by_table_and_worker_root_source": {
        f"{table}/{source}": count
        for (table, source), count in
        Counter((row[0], row[5]) for row in mismatches).items()
    },
    "mismatch_writers": [
        {"table": int(table), "node_or_symbol_slot": int(key),
         "worker_value": int(local), "worker_function": writers.get(local),
         "worker_root_source": int(worker_source), "ordered_root_source": int(ordered_source)}
        for table, key, local, _, _, worker_source, _, ordered_source, _ in mismatches
    ],
    "modes": {},
}
for name in ("trace", "receipt", "early", "cohorts", "prefix-alias"):
    if not (args.runs / f"{name}.log.gz").exists():
        continue
    packets = tokens(name, "NATIVE_PACKET")
    projected = tokens(name, "LIVE_STATE_VERIFIED")
    result["modes"][name] = {
        "second_packet_ms_after_demand": int(packets[-1][-1]) / 1e6 if len(packets) == 2 else None,
        "receipt_wait_ms": [int(r[-1]) / 1e6 for r in tokens(name, "LIVE_PREP_RECEIPT")],
        "early_callback_ms": [int(r[-1]) / 1e6 for r in tokens(name, "LIVE_PREP_EARLY_ROOT")],
        "exact_and_different_tables": list(map(int, projected[-1][:2])) if projected else None,
        "root_difference_counts": dict(Counter(r[0] for r in
                                               tokens(name, "LIVE_PREP_ROOT_COHORT"))),
    }

args.output.write_text(json.dumps(result, indent=2) + "\n")
