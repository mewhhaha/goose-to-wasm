"""Rebase the worker's checked tables onto the ordered call's input."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from images import load_images

NODE = np.dtype([
    ("integer", "<i8"), ("flags", "<i8"),
    *((s, "<i4") for s in ("kind", "token", "first", "last", "next", "left", "right",
                           "third", "type_id", "symbol", "scope", "aux")),
])
TYPE = np.dtype([
    *((s, "<i8") for s in ("kind", "element", "count", "declaration", "first", "flags", "name_token",
                           "size", "align", "array_kind", "storage", "length_storage", "padding",
                           "pool", "index_type", "prefix", "tail", "arguments")),
    ("length_explicit", "u1"), ("codegen_memo", "<i8"), ("cc_memo_id", "<i4"),
    ("cc_memo_flags", "<u4"), ("cc_frame_size_cache", "<i8"), ("cc_region_width_cache", "<i4"),
])
SYMBOL = np.dtype([(s, "<i8") for s in (
    "name_token", "type_id", "node", "scope", "slot", "flags", "next", "owner",
    "offset", "index", "provenance", "name_next", "component_owner", "component")])
EXTRA = np.dtype([
    *((s, "<i4") for s in ("node", "origin", "captures", "named_results", "coerced_type",
                           "expansion_binding")), ("wide_aux", "<i8"),
])
SCOPE = np.dtype([
    *((s, "<i8") for s in ("parent", "function_node", "depth", "namespace_node", "frame_root",
                           "first_variable", "outer_exits")),
    ("decl_count", "<i4"), ("has_fn_or_type", "u1"), ("has_namespace", "u1"),
    ("small_decls", "<i4", (4,)), ("small_hashes", "<i4", (4,)),
])
BINDING = np.dtype([("parameter", "<i8"), ("value", "<i8"), ("next", "<i8"), ("literal", "u1")])
SPEC = np.dtype([
    ("original", "<i8"), ("symbol", "<i8"), ("binding_start", "<i8"), ("binding_count", "<i8"),
    ("binding_hash", "<u8"), ("next_spec", "<i8"), ("next_hash", "<i8"),
])
TYPES = "Program.types"
NODES = "Program.nodes"
SYMBOLS = "Program.symbols"
SCOPES = "Checker.scopes"
TOKENS = "Program.tokens"
EXTRAS = "Program.node_extras"
VARIABLES = "Checker.variables"
SYNTAX = "Checker.syntax_nodes"


def typed(snapshot, name, dtype):
    image = snapshot[name]
    if len(image) == 0:
        return np.empty(0, dtype=dtype)
    assert image.shape[1] == dtype.itemsize, (name, image.shape, dtype)
    return image.reshape(-1).view(dtype)


class Maps:
    def __init__(self, fork, worker, ordered_in):
        self.fork = fork
        self.worker = worker
        self.input = ordered_in
        self.types = self.type_map()

    def linear(self, table, values):
        lo, hi = len(self.fork[table]), len(self.worker[table])
        mask = (values >= lo) & (values < hi)
        values[mask] += len(self.input[table]) - lo

    def apply(self, table, values):
        if table == TYPES:
            mask = (values >= 0) & (values < len(self.types))
            values[mask] = self.types[values[mask]]
        else:
            self.linear(table, values)

    def type_map(self):
        start = len(self.fork[TYPES])
        shared = {}
        for i, row in enumerate(typed(self.input, TYPES, TYPE)[start:], start=start):
            if self.stable_slice(row):
                shared.setdefault(row.tobytes(), i)
        result = list(range(start))
        self.type_aliases = []
        i_ordered = len(self.input[TYPES])
        for i, row in enumerate(typed(self.worker, TYPES, TYPE)[start:], start=start):
            existing = shared.get(row.tobytes()) if self.stable_slice(row) else None
            if existing is not None:
                result.append(existing)
                self.type_aliases.append(
                    {"worker": i, "canonical": existing, "element": int(row["element"])})
            else:
                result.append(i_ordered)
                i_ordered += 1
        assert len(set(result)) == len(result)
        return np.array(result, dtype=np.int64)

    def stable_slice(self, row):
        return (row["kind"] == 6 and row["flags"] == 4 and
                0 <= row["element"] < len(self.fork[TYPES]) and
                all(row[f] < 0 for f in ("declaration", "first", "name_token", "pool",
                                          "index_type", "tail", "arguments")))

    def nodes(self, rows):
        for field in ("first", "last", "next", "left", "right", "third"):
            self.apply(NODES, rows[field])
        self.apply(TOKENS, rows["token"])
        self.apply(TYPES, rows["type_id"])
        self.apply(SCOPES, rows["scope"])
        # 'symbol' can instead hold a node ID. The newly appended ID ranges
        # of these two tables are disjoint on this capture.
        assert len(self.worker[SYMBOLS]) < len(self.fork[NODES])
        symbols = rows["symbol"]
        self.apply(NODES, symbols)
        self.apply(SYMBOLS, symbols)
        type_aux = np.isin(rows["kind"], [18, 19, 30, 32, 43])
        aux = rows["aux"][type_aux]
        self.apply(TYPES, aux)
        rows["aux"][type_aux] = aux
        # The new node band cannot contain type IDs.
        self.apply(NODES, rows["aux"])

    def relocated_types(self, rows):
        for key in ("element", "index_type"):
            self.apply(TYPES, rows[key])
        for key in ("declaration", "first", "tail", "arguments"):
            self.apply(NODES, rows[key])
        self.apply(TOKENS, rows["name_token"])
        for gives_type in (False, True):
            mask = np.isin(rows["kind"], [8, 9]) == gives_type
            selected = rows["pool"][mask]
            self.apply(TYPES if gives_type else SYMBOLS, selected)
            rows["pool"][mask] = selected

    def symbols(self, rows):
        fields = {TOKENS: ("name_token",), TYPES: ("type_id",),
                  NODES: ("node", "owner", "component"), SCOPES: ("scope",),
                  SYMBOLS: ("next", "provenance", "name_next", "component_owner")}
        for table, names in fields.items():
            for field in names:
                self.apply(table, rows[field])

    def extras(self, rows):
        held = rows["node"]
        stored = held <= -2
        syntax = -2 - held[stored]
        self.apply(NODES, syntax)
        held[stored] = -2 - syntax
        for key in ("node", "origin", "captures", "named_results", "expansion_binding"):
            self.apply(NODES, rows[key])
        self.apply(TYPES, rows["coerced_type"])

    def scopes(self, rows):
        fields = {SCOPES: ("parent", "frame_root"), NODES: ("function_node", "namespace_node"),
                  SYMBOLS: ("small_decls",), VARIABLES: ("first_variable",),
                  "Checker.outer_exits": ("outer_exits",)}
        for table, names in fields.items():
            for field in names:
                self.apply(table, rows[field])

    def specs(self, rows):
        for table, field in [(NODES, "original"), (SYMBOLS, "symbol"), ("Checker.bindings", "binding_start"),
                             ("Checker.specializations", "next_spec"), ("Checker.specializations", "next_hash")]:
            self.apply(table, rows[field])

    def bindings(self, rows):
        # Persistent binding rows preserve a scratch "next" from the trial.
        for table, field in [(NODES, "parameter"), (TYPES, "value"), ("Checker.binding_work", "next")]:
            self.apply(table, rows[field])


SCHEMA = [
    (NODES, NODE, Maps.nodes), (TYPES, TYPE, Maps.relocated_types),
    (SYMBOLS, SYMBOL, Maps.symbols), (EXTRAS, EXTRA, Maps.extras), (SCOPES, SCOPE, Maps.scopes),
    (SYNTAX, NODE, Maps.nodes), ("Checker.bindings", BINDING, Maps.bindings),
    ("Checker.specializations", SPEC, Maps.specs),
]


def row_map(maps, table, length):
    if table == TYPES:
        return maps.types
    indices = np.arange(length, dtype=np.int64)
    maps.apply(table, indices)
    return indices


def build(maps, table, dtype, relocate):
    """Apply only changes in the worker. The ordered output is unavailable here."""
    start, after, target = (typed(s, table, dtype) for s in (maps.fork, maps.worker, maps.input))
    assert len(start) <= len(after) and len(start) <= len(target)
    addresses = row_map(maps, table, len(after))
    complete = np.empty(max(len(target), max(addresses) + 1), dtype=dtype)
    complete[:len(target)] = target

    prefix = len(start)
    differences = after[:prefix] != start
    source = np.concatenate([np.flatnonzero(differences), np.arange(prefix, len(after))])
    remapped = after[source].copy()
    relocate(maps, remapped)
    prefix_source = source[source < prefix]
    cut = len(prefix_source)
    conflicts = {}
    for field in dtype.names:
        old = start[field][prefix_source]
        new = after[field][prefix_source]
        existing = target[field][prefix_source]
        replacement = remapped[field][:cut]
        changed = old != new
        conflict = changed & (old != existing) & (replacement != existing)
        if conflict.any():
            conflicts[field] = int(np.count_nonzero(conflict))
        complete[field][prefix_source] = np.where(changed, replacement, existing)
    to = addresses[source[cut:]]
    aliases = to < len(target)
    bad_aliases = int(np.count_nonzero(remapped[cut:][aliases] != target[to[aliases]]))
    complete[to[~aliases]] = remapped[cut:][~aliases]
    return complete, dict(changed_existing=cut, worker_appends=len(after) - prefix,
                          conflicts=conflicts, bad_aliases=bad_aliases)


def compare(candidate, expected, prior, name):
    assert len(candidate) == len(expected), (name, len(candidate), len(expected))
    mask = candidate != expected
    differences = {}
    for field in candidate.dtype.names:
        c, e = candidate[field], expected[field]
        selected = c != e
        if selected.any():
            ids = np.flatnonzero(selected) if selected.ndim == 1 else np.unique(np.nonzero(selected)[0])
            diffs = [{"row": int(i), "relocated": c[i].tolist(), "ordered": e[i].tolist()}
                     for i in ids[:8]]
            differences[field] = {"rows": len(ids), "examples": diffs}
    report = dict(rows=len(expected), mismatched_rows=int(mask.sum()),
                  mismatched_worker_append_rows=int(mask[prior:].sum()),
                  differing_fields=differences)
    if "kind" in expected.dtype.names:
        report["mismatched_by_kind"] = dict(Counter(map(int, expected["kind"][mask])))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, default=Path("images"))
    p.add_argument("--layout", type=Path, default=Path("layout.h"))
    p.add_argument("--out", type=Path, default=Path("relocation.json"))
    args = p.parse_args()
    fork, worker, ordered_in, ordered_out = load_images(args.images, args.layout)
    maps = Maps(fork, worker, ordered_in)
    result = {"type_aliases": maps.type_aliases, "tables": {}}
    for table, dtype, transform in SCHEMA:
        data, report = build(maps, table, dtype, transform)
        report.update(compare(data, typed(ordered_out, table, dtype), len(ordered_in[table]), table))
        result["tables"][table] = report
        print(table, report["mismatched_rows"], report["conflicts"], flush=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
