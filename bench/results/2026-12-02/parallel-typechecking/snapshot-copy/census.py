#!/usr/bin/env python3
"""Size checked arithmetic spans on the frozen Blot2 program."""
import argparse
from collections import Counter
import json
from pathlib import Path


N_INTEGER, N_FLOAT, N_BOOL, N_NAME, N_BINARY = 12, 13, 15, 17, 19
F_CHECKED, F_REACHABLE, F_SYNTHETIC = 256, 8192, 17179869184
OPERATORS = {21, 22, 23, 24, 25, 49, 50, 51}
PRIMITIVES = set(range(2, 12))


def summary(nodes, leaf_kinds=None):
    shapes = {}
    internal = set()
    for node in nodes:
        flags = node["flags"]
        if (flags & (F_CHECKED | F_REACHABLE)) != (F_CHECKED | F_REACHABLE) or flags & F_SYNTHETIC:
            continue
        if node["kind"] == N_BINARY and node["integer"] in OPERATORS and node["aux"] in PRIMITIVES:
            if node["left"] < 0 or node["right"] < 0:
                continue
            left, right = (nodes[node[key]] for key in ("left", "right"))
            if left["type_id"] != node["type_id"] or right["type_id"] != node["type_id"]:
                continue
            if leaf_kinds is not None and not all(n["id"] in shapes or n["kind"] in leaf_kinds for n in (left, right)):
                continue
            spans = [shapes.get(n["id"], (0, Counter({n["kind"]: 1}))) for n in (left, right)]
            shapes[node["id"]] = (1 + sum(n for n, _ in spans), spans[0][1] + spans[1][1])
            internal.update(n["id"] for n in (left, right) if n["id"] in shapes)

    sizes, leaves = Counter(), Counter()
    for root in shapes.keys() - internal:
        size, boundary = shapes[root]
        sizes[size] += 1
        leaves.update(boundary)
    return {
        "root_sizes": dict(sorted(sizes.items())),
        "leaf_kinds": dict(sorted(leaves.items())),
        "operators": len(shapes),
        "operators_in_spans_of_two_or_more": sum(size * count for size, count in sizes.items() if size >= 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checked_ir", type=Path)
    args = parser.parse_args()
    with args.checked_ir.open() as stream:
        nodes = json.load(stream)["nodes"]
    print(json.dumps({
        "nodes": len(nodes),
        "any_leaf": summary(nodes),
        "plain_leaves": summary(nodes, {N_INTEGER, N_FLOAT, N_BOOL, N_NAME}),
        "literal_leaves": summary(nodes, {N_INTEGER, N_FLOAT, N_BOOL}),
    }, indent=2))
