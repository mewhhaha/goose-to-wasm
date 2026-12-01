#!/usr/bin/env python3
"""Compare the exclusive allocation counts for both copies of a captured body."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--function", type=int, required=True)
args = parser.parse_args()
events = defaultdict(list)
children = defaultdict(list)
functions = defaultdict(dict)
lengths = None
with gzip.open(args.trace, "rt") as lines:
    for line in lines:
        if line.startswith("LIVE_PREP_EVENT "):
            _, role, slot, parent, category, fn, *pairs = line.split()
            node, owner, tag, function, *counts = map(int, (slot, parent, category, fn, *pairs))
            assert node == len(events[role])
            events[role].append((tag, function, counts))
            children[role, owner].append(node)
        elif line.startswith("LIVE_PREP_FUNCTION "):
            _, role, *fields = line.split()
            row = dict(zip(("function", "canonical_id", "kind", "token", "flags", "owner",
                            "canonical_owner", "origin", "canonical_origin", "captures",
                            "type", "result", "canonical_result", "symbol", "key_words"),
                           map(int, fields), strict=True))
            functions[role][row["function"]] = row
        elif line.startswith("LIVE_CHECKPOINT_NODE_LENGTH "):
            lengths = list(map(int, line.split()[1:]))


def report(role, function):
    result = []
    for index, (tag, fn, counts) in enumerate(events[role]):
        if fn != function or tag not in (1, 11):
            continue
        direct = []
        for field in range(0, len(counts), 2):
            children_rows = (events[role][child][2] for child in children[role, index])
            direct.append(counts[field + 1] - counts[field] -
                          sum(row[field + 1] - row[field] for row in children_rows))
        result.append(dict(event=index, category=tag,
                           exclusive=dict(zip(("nodes", "types", "tokens", "specializations"),
                                              direct, strict=True))))
    assert len(result) == 2, (role, function, result)
    return dict(**functions[role][function], allocation_events=result)


worker = report("W", args.function)
ordered = report("P", worker["canonical_id"])
assert worker["token"] == ordered["token"] and worker["kind"] == ordered["kind"]
assert worker["canonical_result"] == ordered["canonical_result"]
args.output.write_text(json.dumps({
    "worker": worker, "coordinator": ordered, "node_lengths": lengths,
}, indent=2) + "\n")
