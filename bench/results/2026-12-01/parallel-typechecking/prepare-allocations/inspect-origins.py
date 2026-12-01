#!/usr/bin/env python3
"""Locate the first divergent allocation and its matching ordered operation."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
events = defaultdict(list)
operations = defaultdict(list)
types = defaultdict(dict)
operand_map = defaultdict(dict)
ordered_nodes = {}
owner = lengths = None
with gzip.open(args.trace, "rt") as lines:
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        tag, *word = fields
        if tag == "LIVE_PREP_EVENT":
            role, *row = word
            event, parent, category, fn, begin, end, ty0, ty1, tok0, tok1, spec0, spec1 = map(int, row)
            assert event == len(events[role])
            events[role].append(dict(parent=parent, category=category, function=fn, nodes=[begin, end],
                                     types=[ty0, ty1], tokens=[tok0, tok1], specs=[spec0, spec1]))
        elif tag == "LIVE_PREP_OPERATION":
            role, *row = word
            operations[role].append(dict(zip(
                ("slot", "function", "canonical_id", "token", "opcode", "type", "symbol", "key_words"),
                map(int, row), strict=True)))
        elif tag == "LIVE_PREP_TYPE":
            role, fn, position, *row = word
            types[(role, int(fn))][int(position)] = dict(zip(
                ("id", "kind", "element", "declaration", "flags", "token", "arguments", "pool", "index_type"),
                map(int, row), strict=True))
        elif tag == "LIVE_PREP_OPERAND_MAP":
            fn, pos, _, canonical = map(int, word)
            operand_map[fn][pos] = canonical
        elif tag == "LIVE_PREP_ORDERED_NODE":
            node, kind, token, ty, symbol = map(int, word)
            ordered_nodes[node] = {"kind": kind, "token": token, "type": ty, "symbol": symbol}
        elif tag == "LIVE_CHECKPOINT_NODE_OWNER":
            owner = tuple(map(int, word))
        elif tag == "LIVE_CHECKPOINT_NODE_LENGTH":
            lengths = tuple(map(int, word))
assert owner and lengths and events["S"]


def details(role, op):
    fn = op["function"]
    matching = [event for event in events[role] if event["category"] == 5 and event["function"] == fn]
    return {**op, "operands": types[role, fn], "allocation": matching}


_, fn, category, _ = owner
assert category == 5
worker, = (op for op in operations["W"] if op["function"] == fn)
canonical_types = operand_map[fn]
candidates = []
for op in operations["P"]:
    if op["opcode"] != worker["opcode"]:
        continue
    operands = types["P", op["function"]]
    if operands.keys() != types["W", fn].keys():
        continue
    if all(pos in canonical_types and v["id"] == canonical_types[pos] for pos, v in operands.items()):
        candidates.append(details("P", op))
result = {
    "node_lengths": lengths,
    "worker_operation": details("W", worker),
    "canonical_operand_ids": canonical_types,
    "predecessor_exact_operands": candidates,
    "ordered_first_divergent_node": ordered_nodes[lengths[-1]],
    "serial_event_containing_first_divergence": [
        e for e in events["S"] if e["nodes"][0] <= lengths[-1] < e["nodes"][1]
    ][-6:],
    "operation_counts": {role: len(rows) for role, rows in operations.items()},
}
args.output.write_text(json.dumps(result, indent=2) + "\n")
