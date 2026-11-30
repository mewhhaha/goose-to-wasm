"""Use checker-frame ownership to locate duplicate allocations before the join."""
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
import argparse
import json
import sys

import numpy as np

TABLES = (
    "Program.nodes", "Program.types", "Program.symbols", "Checker.scopes",
    "Program.tokens", "Program.text", "Checker.effects", "Checker.need_frames",
    "Checker.specializations", "Checker.bindings", "Checker.operation_functions",
)


@dataclass
class Event:
    category: int
    function: int
    token: int
    first: tuple
    end: tuple = ()
    children: list = field(default_factory=list)

    def segments(self, table):
        at = self.first[table]
        for child in self.children:
            if at > child.first[table]:
                raise ValueError("append cursor moved backwards")
            yield range(at, child.first[table])
            at = child.end[table]
        if at > self.end[table]:
            raise ValueError("append cursor moved backwards")
        yield range(at, self.end[table])


def read_events(path):
    trees = {phase: [] for phase in "WPS"}
    stack = {phase: [] for phase in trees}
    for line in path.read_text().splitlines():
        if not line.startswith("OWN "):
            continue
        _, stage, *words = line.split()
        kind, target, token, *values = map(int, words)
        assert len(values) == len(TABLES)
        if kind in (1, 3, 5):
            node = Event(kind, target, token, tuple(values))
            active = stack[stage]
            if active:
                active[-1].children.append(node)
            else:
                trees[stage].append(node)
            active.append(node)
        else:
            node = stack[stage].pop()
            assert kind == node.category + 1
            if kind == 2:
                assert node.function == target
            else:
                node.function = target
            node.end = tuple(values)
    assert all(not frames for frames in stack.values())
    return trees


def all_events(trees):
    for node in trees:
        yield node
        yield from all_events(node.children)


def instance_keys(state, fork, model):
    table = "Checker.specializations"
    typed = model.typed
    specs = typed(state, table, model.SPEC)
    bindings = typed(state, "Checker.bindings", model.BINDING)
    symbols = typed(state, "Program.symbols", model.SYMBOL)
    max_node = len(fork["Program.nodes"])
    max_type = len(fork["Program.types"])
    result = {}
    for row in specs[len(fork[table]):]:
        orig, start, length, symbol = (int(row[k]) for k in
                                       ("original", "binding_start", "binding_count", "symbol"))
        if orig >= max_node:
            continue
        triples = tuple((int(b["parameter"]), int(b["value"]), bool(b["literal"]))
                        for b in bindings[start:start+length])
        if not all(p < max_node and 0 <= t < max_type for p, t, _ in triples):
            continue
        result[int(symbols[symbol]["node"])] = (orig, triples)
    return result


def operation_keys(state, fork, model):
    table = "Checker.operation_functions"
    nodes = model.typed(state, "Program.nodes", model.NODE)
    types = model.typed(state, "Program.types", model.TYPE)
    stable_types = len(fork["Program.types"])
    stable_nodes = len(fork["Program.nodes"])

    def operand(type_id, depth=0):
        if not 0 <= type_id < len(types) or depth == 15:
            return None
        row = types[type_id]
        kind, flags, storage, length, pool, index_type = (int(row[k]) for k in
            ("kind", "flags", "storage", "length_storage", "pool", "index_type"))
        if pool >= 0 or index_type >= stable_types:
            return None
        base = (kind, flags, storage, length, pool, index_type)
        if kind in (8, 9, 11):
            decl = int(row["declaration"])
            return base + (decl,) if 0 <= decl < stable_nodes else None
        if kind in (3, 4):
            return base + (int(row["count"]),)
        if kind in (5, 6, 7):
            element = operand(int(row["element"]), depth + 1)
            return base + (int(row["count"]), int(row["array_kind"]), element) if element else None
        return base if kind in (1, 2) else None

    result = {}
    functions = state[table].view("<i8").ravel()
    for value in functions[len(fork[table]):]:
        fn = int(value)
        node = nodes[fn]
        formal = int(node["first"])
        shape = []
        while formal >= 0:
            shape.append(operand(int(nodes[formal]["type_id"])))
            formal = int(nodes[formal]["next"])
        if shape and None not in shape:
            result[fn] = (int(node["aux"]), tuple(shape))
    return result


def by_key(roots, instances, operations, max_node):
    events = defaultdict(list)
    for node in all_events(roots):
        fn = node.function
        if fn < max_node:
            key = ("declaration", fn)
        elif fn in instances:
            key = ("instance", *instances[fn])
        elif fn in operations:
            key = ("operation", *operations[fn])
        else:
            continue
        events[(node.category, *key)].append(node)
    return events


def append_sizes(inputs, tables):
    fork, worker, before, after = inputs
    return {table: dict(worker=len(worker[table])-len(fork[table]),
                        ordered=len(after[table])-len(before[table]))
            for table in tables}


def propose(inputs, trees, model, mapping=None):
    fork, worker, before, after = inputs
    max_node = len(fork["Program.nodes"])
    early = by_key(trees["W"], instance_keys(worker, fork, model),
                   operation_keys(worker, fork, model), max_node)
    predecessor = by_key(trees["P"], instance_keys(before, fork, model),
                         operation_keys(before, fork, model), max_node)
    duplicate_keys = early.keys() & predecessor.keys()
    eligible = [(key, early[key][0], predecessor[key][0]) for key in sorted(duplicate_keys)
                if len(early[key]) == len(predecessor[key]) == 1]
    tables = append_sizes(inputs, TABLES)
    examples = defaultdict(list)
    mismatches = defaultdict(list)
    for table_id, table in enumerate(TABLES):
        collect = {}
        targets = set()
        skips = Counter()
        for key, candidate, prior in eligible:
            try:
                private = list(chain.from_iterable(candidate.segments(table_id)))
                canonical = list(chain.from_iterable(prior.segments(table_id)))
            except ValueError:
                skips["shrunk"] += 1
                continue
            if len(private) != len(canonical):
                skips["different_size"] += 1
                mismatches[table].append(dict(key=key, worker=candidate.function, prior=prior.function,
                                              sizes=[len(private),len(canonical)]))
                continue
            if not private:
                continue
            if min(private) < len(fork[table]) or max(private) >= len(worker[table]) or \
               min(canonical) < len(fork[table]) or max(canonical) >= len(before[table]):
                skips["outside_appends"] += 1
                continue
            if len(set(private)) != len(private) or len(set(canonical)) != len(canonical) or \
               any(x in collect for x in private) or any(x in targets for x in canonical):
                skips["overlapping_segment"] += 1
                continue
            collect.update(zip(private, canonical))
            targets.update(canonical)
            if table in TABLES[:4] and len(private) >= 5:
                examples[table].append(dict(key=key, worker_function=candidate.function,
                                            earlier_function=prior.function, rows=len(private)))
        if mapping is not None:
            mapping[table] = collect
        get = tables[table]
        get["matched_exclusive_rows"] = len(collect)
        get["remaining_append_gap"] = get["worker"] - get["ordered"] - len(collect)
        get["skips"] = dict(skips)
    return dict(table_rows=tables, examples=dict(examples), different_size=dict(mismatches),
                checked_events={k:len(list(all_events(v))) for k,v in trees.items()},
                function_keys=len(duplicate_keys), unique_keys=len(eligible),
                unique_by_category=dict(Counter(f"{key[0]} {key[1]}" for key, _, _ in eligible)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("trace", "images", "layout", "prior_scripts", "out"):
        p.add_argument("--" + name.replace("_", "-"), type=Path, required=True)
    args = p.parse_args()
    sys.path.insert(0, str(args.prior_scripts.resolve()))
    from images import load_images
    import relocate
    data = propose(load_images(args.images, args.layout), read_events(args.trace), relocate)
    args.out.write_text(json.dumps(data, indent=2) + "\n")
    print(data["function_keys"], "shared keys;", data["unique_keys"], "unique")
    for k,v in data["table_rows"].items():
        print(k,v)


if __name__ == "__main__":
    main()
