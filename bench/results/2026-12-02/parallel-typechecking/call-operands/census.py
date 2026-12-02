#!/usr/bin/env python3
"""Bound the receiver and argument time reachable by a parameter-path worker."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "ir", "trace", "report"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    ids = {name: int(number) for name, number in
           re.findall(r"^let ([A-Z0-9_]+): i64 = (\d+);", args.model.read_text(), re.M)}
    with args.ir.open("rb") as stream:
        ir_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    with args.ir.open() as stream:
        ir = json.load(stream)
    nodes, symbols = ir["nodes"], ir["symbols"]

    def operand(root, owner):
        depth = 0
        while root >= 0 and depth <= 8:
            node = nodes[root]
            kind = node["kind"]
            dereference = (kind == ids["N_UNARY"] and node["flags"] & ids["F_SYNTHETIC"] and
                           node["integer"] == ids["T_MUL"])
            if kind == ids["N_MEMBER"] or dereference:
                root = node["left"]
                depth += 1
                continue
            if kind == ids["N_NAME"] and 0 <= node["symbol"] < len(symbols):
                symbol = symbols[node["symbol"]]
                if symbol["owner"] == owner and symbol["flags"] & ids["S_PARAMETER"]:
                    return "member" if depth else "parameter"
            if depth == 0 and kind in (ids["N_INTEGER"], ids["N_FLOAT"], ids["N_BOOL"]):
                return "literal"
            break
        return "other"

    costs, selection = Counter(), Counter()
    with gzip.open(args.trace, "rt") as stream:
        for line in stream:
            owner, call, phase, ns = map(int, line.split())
            if phase == 1:
                costs[owner, call] += ns
            elif phase == 2:
                selection[owner, call] += ns
    counts, time = Counter(), Counter()
    for (owner, call), elapsed in costs.items():
        groups = ["all"]
        if (owner < len(nodes) and call < len(nodes) and nodes[call]["kind"] == ids["N_CALL"] and
                nodes[owner]["kind"] == ids["N_FUNCTION"] and nodes[owner]["origin"] < 0):
            groups.append("stable_owner")
            kinds = []
            arg = nodes[call]["first"]
            while arg >= 0 and len(kinds) < 256:
                kinds.append(operand(arg, owner))
                arg = nodes[arg]["next"]
            if "member" in kinds or "parameter" in kinds:
                groups.append("any_parameter_path")
            if "member" in kinds:
                groups.append("any_member_path")
            if kinds and arg < 0 and "other" not in kinds:
                groups.append("every_operand")
                if any(kind != "literal" for kind in kinds):
                    groups.append("every_operand_including_parameter")
        for group in groups:
            counts[group] += 1
            time[group] += elapsed

    seen = set()
    selection_counts, selection_time = Counter(), Counter()
    for (owner, call), elapsed in selection.items():
        groups = ["all"]
        if call < len(nodes) and nodes[call]["kind"] == ids["N_CALL"]:
            target = nodes[call]["symbol"]
            if target >= 0 and symbols[target]["flags"] & ids["S_FUNCTION"]:
                function = symbols[target]["node"]
                if function >= 0:
                    specialized = nodes[function]["origin"] >= 0
                    groups.append("specialized" if specialized else "ordinary")
                    arg = nodes[call]["first"]
                    shapes = []
                    while arg >= 0 and len(shapes) < 256:
                        n = nodes[arg]
                        shapes.append((n["kind"], n["type_id"], n["coerced_type"]))
                        arg = n["next"]
                    if arg < 0:
                        key = (target, tuple(shapes))
                        if key in seen:
                            groups.append("repeat_specialized" if specialized else "repeat_ordinary")
                        seen.add(key)
        for group in groups:
            selection_counts[group] += 1
            selection_time[group] += elapsed
    report = {
        "ir_sha256": ir_hash,
        "trace_sha256": hashlib.sha256(args.trace.read_bytes()).hexdigest(),
        "groups": {name: {"calls": count, "argument_ms": time[name] / 1e6} for name, count in counts.items()},
        "selection_groups": {
            name: {"calls": count, "selection_ms": selection_time[name] / 1e6}
            for name, count in selection_counts.items()
        },
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
