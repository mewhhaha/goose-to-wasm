"""Build a candidate checker publication from launch, worker, and demand images."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct

import numpy as np

from images import MAGIC, load_images
from inventory import scalars
from relocate import (
    Maps, SCHEMA, NODES, TYPES, SYMBOLS, TOKENS, SCOPES, EXTRAS, VARIABLES, SYNTAX,
    build, compare, typed,
)


def record(cols, letter="<i8"):
    return np.dtype([(c, letter) for c in cols.split()])


def column(image, name, dtype):
    return image[name].reshape(-1).view(dtype)


EFFECTS = "Checker.effects"
ROOTS = "Checker.roots"
RETURNS = "Checker.return_roots"
FRAMES = "Checker.need_frames"
EDGES = "Checker.need_edges"
SPEC = "Checker.specializations"

EFFECT = record("function_node root kind next")
EFFECT_LIST = np.dtype([("first", "<i8"), ("last", "<i8"), ("count", "<i4")])
ROOT = record("value root kind next", "<i4")
RETURN = record("function_node index root kind next")
VARIABLE = np.dtype([("symbol", "<i8"),
    *((name, "u1") for name in ("assigned", "maybeassigned", "global_initialized", "readonly")),
    *((name, "<i8") for name in ("narrowed", "next_frame", "literal_use", "writable_use",
                                 "nonnegative", "nonnegative_use", "born", "seen", "seen_at")),
])
FRAME = record("function_node parent")
EDGE = record("function_node token path")
INSTANTIATION = record("declaration token")
SPECIALIZATION_ROW = record("head tail")

EMPTY_OR_SCRATCH = {
    "Checker.checking", "Checker.loop_stack", "Checker.interval_work", "Checker.integer_work",
    "Checker.binding_work", "Program.instantiation_stack", "Program.type_properties",
    "Program.type_scan_marks", "Program.enum_fixed_cache", "Checker.effect_table",
}
CACHES = {"list_first", "list_other_first", "eff_fn0", "eff_fn1"}


def offsets(sources):
    names = {}
    for group, filename in (("Program", "model"), ("Checker", "checker")):
        pos = 0
        fields = {}
        for field, width, ref in scalars(sources / f"{filename}.goose", group):
            if not ref:
                fields[field] = (pos, width)
            pos += width
        names[group] = (pos, fields)
    return names


class Merge(Maps):
    def __init__(self, fork, worker, before, sources, edge):
        self.raw = offsets(sources)
        self.tables = {}
        self.scalars = {"Program": before.program.copy(), "Checker": before.checker.copy()}
        self.report = {}
        self.edge = edge
        super().__init__(fork, worker, before)
        self.effect_indices = self.build_effect_indices()
        self.flow_offset = self.field(before, "Checker", "flow_clock") - self.field(fork, "Checker", "flow_clock")
        self.fork_flow = self.field(fork, "Checker", "flow_clock")

    def field(self, image, group, name):
        total, fields = self.raw[group]
        pos, width = fields[name]
        data = getattr(image, group.lower())
        assert len(data) == total and width in (1,8), (group, name)
        return struct.unpack_from("<B" if width == 1 else "<q", data, pos)[0]

    def set_field(self, group, name, value):
        pos, width = self.raw[group][1][name]
        struct.pack_into("<B" if width == 1 else "<q", self.scalars[group], pos, value)

    def build_effect_indices(self):
        first = len(self.fork[EFFECTS])
        prior = typed(self.input, EFFECTS, EFFECT)
        early = typed(self.worker, EFFECTS, EFFECT)
        assert len(prior) >= first
        keys = {}
        for i, row in enumerate(prior):
            keys[(int(row["function_node"]), int(row["root"]), int(row["kind"]))] = i
        result = list(range(first))
        at = len(prior)
        duplicates = 0
        for row in early[first:]:
            # The imported effect list belongs to an original function;
            # worker-local function/symbol IDs must not alias ordered ones.
            is_stable = row["function_node"] < len(self.fork[NODES]) and row["root"] < len(self.fork[SYMBOLS])
            key = (int(row["function_node"]), int(row["root"]), int(row["kind"]))
            found = keys.get(key) if is_stable else None
            if found is not None and found >= first:
                result.append(found)
                duplicates += 1
            else:
                result.append(at)
                at += 1
        self.duplicate_effects = duplicates
        return np.array(result, dtype=np.int64)

    def apply(self, table, values):
        if table != EFFECTS:
            super().apply(table, values)
            return
        mask = (values >= 0) & (values < len(self.effect_indices))
        values[mask] = self.effect_indices[values[mask]]

    def relocate(self, rows, fields):
        for table, keys in fields.items():
            for k in keys:
                self.apply(table, rows[k])

    def set_table(self, table, rows):
        self.tables[table] = np.ascontiguousarray(rows)

    def record_table(self, table, dtype, transform):
        rows, info = build(self, table, dtype, transform)
        self.report[table] = info
        self.set_table(table, rows)

    def indexed(self, table, dtype, index_space, default, transform=lambda row: None):
        f, w, d = (typed(image, table, dtype) for image in (self.fork, self.worker, self.input))
        assert len(w) >= len(f), table
        indexes = np.arange(len(w), dtype=np.int64)
        if index_space == TYPES:
            self.apply(TYPES, indexes)
        else:
            start = len(self.fork[index_space])
            indexes[start:] += len(self.input[index_space]) - start
        size = max(len(d), int(indexes.max())+1 if len(w) else 0)
        if dtype.names:
            default = np.array(default, dtype=dtype)[()]
        output = np.full(size, default, dtype=dtype)
        output[:len(d)] = d
        old = np.full(len(w), default, dtype=dtype)
        old[:len(f)] = f
        if dtype.names:
            changed = w != old
        elif w.ndim == 1:
            changed = w != old
        else:
            changed = np.any(w != old, axis=tuple(range(1, w.ndim)))
        data = w[changed].copy()
        transform(data)
        output[indexes[changed]] = data
        self.set_table(table, output)

    def variables(self, rows):
        self.relocate(rows, {SYMBOLS: ("symbol","nonnegative"), TYPES: ("narrowed",), VARIABLES: ("next_frame",),
                             TOKENS: ("literal_use", "writable_use", "nonnegative_use")})
        for key in ("born", "seen"):
            values = rows[key]
            values[values > self.fork_flow] += self.flow_offset

    def roots(self, rows):
        values = rows["value"]
        symbolic = values <= -10
        symbols = -10 - values[symbolic]
        self.apply(SYMBOLS, symbols)
        values[symbolic] = -10 - symbols
        self.relocate(rows, {NODES: ("value",), SYMBOLS: ("root",), ROOTS: ("next",)})

    def add_reused_edge(self):
        next_index, function, token, path = self.edge
        first = len(self.fork[EDGES])
        assert first <= next_index <= len(self.worker[EDGES])
        assert not len(self.input["Checker.needs"])
        assert function < len(self.fork[NODES])
        node = self.tables[NODES][function]
        assert node["flags"] & 256
        edge = np.array([(function, token, path)], dtype=EDGE)
        self.relocate(edge, {NODES: ("function_node",), TOKENS: ("token",), FRAMES: ("path",)})
        at = len(self.input[EDGES]) + next_index - first
        prior = self.tables[EDGES]
        self.set_table(EDGES, np.concatenate([prior[:at], edge, prior[at:]]))

    def effects(self):
        before = typed(self.input, EFFECTS, EFFECT)
        initial = len(self.fork[EFFECTS])
        work = typed(self.worker, EFFECTS, EFFECT)[initial:].copy()
        self.relocate(work, {NODES: ("function_node",), SYMBOLS: ("root",), EFFECTS: ("next",)})
        to = self.effect_indices[initial:]
        retained = to < len(before)
        # An imported row may have a different temporary ID; its complete
        # resolved effect must agree and it must already have been installed.
        assert np.array_equal(before[to[retained]], work[retained])
        self.set_table(EFFECTS, np.concatenate([before, work[~retained]]))

    def indices(self):
        rows = self.tables[EXTRAS]
        length = len(self.input["Program.node_extra_direct"])
        positive = np.zeros(max(length, int(rows["node"].max())+1), dtype="<i4")
        negative_rows = np.flatnonzero(rows["node"] < 0)
        cap = len(self.input["Program.node_extra_slots"])
        while (len(negative_rows) - 1) * 2 >= cap:
            cap = max(32, cap * 2)
        negativity = np.zeros(cap, dtype="<i4")
        mask = (1 << 64) - 1
        for i, row in enumerate(rows):
            node = int(row["node"])
            if node >= 0:
                assert positive[node] == 0
                positive[node] = i + 1
            else:
                h = (node * 11400714819323198485) & mask
                slot = (h ^ (h >> 32)) & (cap - 1)
                while negativity[slot]:
                    slot = (slot + 1) & (cap - 1)
                negativity[slot] = i + 1
        self.set_table("Program.node_extra_direct", positive)
        self.set_table("Program.node_extra_slots", negativity)
        self.set_field("Program", "node_extra_neg", len(negative_rows))

        type_count = int(self.types[self.field(self.worker, "Program", "type_indexed")-1])+1
        self.set_field("Program", "type_indexed", type_count)
        types = self.tables[TYPES]
        cap = len(self.input["Program.type_buckets"])
        while type_count > cap:
            cap *= 2
        buckets = np.full((cap, 2), -1, dtype="<i8")
        links = np.full((type_count, 2), -1, dtype="<i8")
        for i, t in enumerate(types[:type_count]):
            h = 1469598103934665603
            declaration = -1 if t["kind"] == 5 else int(t["declaration"])
            for part in (t["kind"], t["element"], t["count"], t["flags"], declaration):
                h = (((h ^ (int(part) & mask)) * 1099511628211) & mask)
                h ^= h >> 29
            h >>= 1
            slot = h & (cap-1)
            links[i,1] = h
            tail = buckets[slot,1]
            if tail >= 0:
                links[tail,0] = i
            else:
                buckets[slot,0] = i
            buckets[slot,1] = i
        self.set_table("Program.type_buckets", buckets)
        self.set_table("Program.type_links", links)

        specs = self.tables[SPEC]
        cap = len(self.input["Checker.spec_hash_table"])
        while cap <= 2*len(specs):
            cap *= 2
        lookup = np.full(cap, -1, dtype="<i4")
        for i, row in enumerate(specs):
            slot = int(row["binding_hash"]) & (cap-1)
            row["next_hash"] = lookup[slot]
            lookup[slot] = i
        self.set_table("Checker.spec_hash_table", lookup)

    def clear_ephemeral(self):
        for table in ("Program.type_properties", "Program.type_scan_marks", "Program.enum_fixed_cache"):
            self.set_table(table, np.empty((0,self.input[table].shape[1]),dtype="u1"))
        self.set_field("Program", "type_scan_stamp", 0)
        for key in CACHES:
            self.set_field("Checker", key, -1)
        original = self.field(self.worker, "Checker", "flow_clock")
        self.set_field("Checker", "flow_clock", original + self.flow_offset)

        effects = self.tables[EFFECTS]
        nodes = self.tables[NODES]
        lists = self.tables["Checker.effect_lists"]
        keys = []
        # The hash table contains only the promoted entries of active
        # functions. Completed functions cannot insert any more effects.
        for fn in np.flatnonzero(lists["count"] > 16):
            if nodes["flags"][fn] & 256:
                continue
            at = int(lists["first"][fn])
            while at >= 0:
                row = effects[at]
                keys.append((int(fn) << 34) | (int(row["root"]) << 4) | (int(row["kind"])+1))
                at = int(row["next"])
        cap = len(self.input["Checker.effect_table"])
        while cap <= (len(keys)+1) * 2:
            cap *= 2
        table = np.zeros(cap, dtype="<u8")
        mask = (1 << 64)-1
        for key in keys:
            h = (key * 11400714819323198485) & mask
            slot = (h ^ (h >> 31)) & (cap-1)
            while table[slot]:
                slot = (slot+1) & (cap-1)
            table[slot] = key
        self.set_table("Checker.effect_table", table)
        self.set_field("Checker", "effect_table_used", len(keys))

    def publish(self):
        for table, dtype, transform in SCHEMA:
            self.record_table(table, dtype, lambda maps, rows, do=transform: do(maps, rows))
        for table, dtype, method in [
            (VARIABLES, VARIABLE, self.variables), (ROOTS, ROOT, self.roots),
            (RETURNS, RETURN, lambda r: self.relocate(r, {NODES: ("function_node",), SYMBOLS: ("root",), RETURNS: ("next",)})),
            (FRAMES, FRAME, lambda r: self.relocate(r, {NODES: ("function_node",), FRAMES: ("parent",)})),
            (EDGES, EDGE, lambda r: self.relocate(r, {NODES: ("function_node",), TOKENS: ("token",), FRAMES: ("path",)})),
        ]:
            self.record_table(table, dtype, lambda maps, rows, do=method: do(rows))
        self.effects()
        self.add_reused_edge()
        for table, index_space, dtype, value_space, default in [
            ("Checker.variable_lookup", SYMBOLS, "<i8", VARIABLES, -1),
            ("Checker.root_nodes", NODES, "<i4", ROOTS, -1), ("Checker.root_symbols", SYMBOLS, "<i4", ROOTS, -1),
            ("Checker.syntax_lookup", NODES, "<i4", SYNTAX, -1), ("Checker.reparse_body_tok", NODES, "<i4", TOKENS, -1),
            ("Checker.node_nonnegative", NODES, "<i8", SYMBOLS, -2),
            ("Checker.environment_heads", NODES, "<i8", "Checker.environments", -1),
        ]:
            self.indexed(table, np.dtype(dtype), index_space, default,
                         (lambda r, v=value_space: self.apply(v,r)) if value_space else (lambda r: None))
        for table, space in [("Checker.effect_lists", EFFECTS), ("Checker.return_root_lists", RETURNS)]:
            self.indexed(table, EFFECT_LIST, NODES, (-1,-1,0),
                         lambda r, v=space: self.relocate(r, {v: ("first","last")}))
        self.indexed("Checker.specialization_rows", SPECIALIZATION_ROW, NODES, (-1,-1),
                     lambda r: self.relocate(r, {SPEC: ("head","tail")}))
        self.indices()
        self.clear_ephemeral()

        for table, group, depth in [
            ("Checker.checking", "Checker", "checking_count"),
            ("Checker.loop_stack", "Checker", "loop_count"),
            ("Program.instantiation_stack", "Program", "instantiation_depth"),
        ]:
            active = self.field(self.fork, group, depth)
            assert self.field(self.worker, group, depth) == active
            assert np.array_equal(self.fork[table][:active], self.worker[table][:active]), table
        for table in ("Checker.integer_work", "Checker.binding_work", "Checker.interval_work"):
            prefix = len(self.fork[table])
            assert np.array_equal(self.fork[table], self.worker[table][:prefix]), table
        for group in ("Program", "Checker"):
            reserve = {("Program", "node_extra_neg"), ("Program", "type_indexed"),
                       ("Program", "type_scan_stamp"), ("Checker", "effect_table_used"),
                       ("Checker", "flow_clock")}
            scratch = {"list_first","list_item","list_index","list_other_first","list_other_item",
                       "list_other_index","eff_fn0","eff_fn1","eff_root0","eff_root1",
                       "eff_kind0","eff_kind1"}
            fields = self.raw[group][1]
            worker = getattr(self.worker, group.lower())
            fork = getattr(self.fork, group.lower())
            for key, (at, size) in fields.items():
                if (group,key) not in reserve and key not in scratch:
                    assert np.array_equal(worker[at:at+size],fork[at:at+size]), (group,key)
        for name in self.fork.tables:
            if name in self.tables or name in EMPTY_OR_SCRATCH:
                continue
            assert np.array_equal(self.fork[name], self.worker[name]), name
        for table, info in self.report.items():
            assert not info["conflicts"] and not info["bad_aliases"], (table, info)
        return self

    def write_patch(self, path):
        changes = []
        for i, (name, original) in enumerate(self.input.tables.items()):
            if name not in self.tables:
                continue
            rows = self.tables[name]
            width = rows.nbytes // len(rows) if len(rows) else original.shape[1]
            plane = rows.view("u1").reshape(len(rows), width)
            assert not len(original) or original.shape[1] == width
            limit = min(len(original), len(plane))
            differences = np.ones(len(plane), dtype=bool)
            differences[:limit] = np.any(plane[:limit] != original[:limit], axis=1)
            ends = np.flatnonzero(np.diff(differences, prepend=False, append=False))
            runs = list(zip(ends[::2], ends[1::2], strict=True))
            if len(rows) != len(original) or runs:
                changes.append((i, len(original), len(rows), width, runs, plane))
        with path.open("wb") as f:
            f.write(struct.pack("<QQQQ", MAGIC, len(changes),
                                len(self.scalars["Program"]), len(self.scalars["Checker"])))
            f.write(self.scalars["Program"])
            f.write(self.scalars["Checker"])
            for i, before, after, width, runs, data in changes:
                f.write(struct.pack("<QQQQQ", i, before, after, width, len(runs)))
                for start, end in runs:
                    f.write(struct.pack("<QQ", int(start), int(end)))
                    f.write(data[start:end])
        return len(changes)

    def compare(self, expected):
        result = {}
        for name, rows in self.tables.items():
            original = expected[name]
            found = {"candidate": len(rows), "ordered": len(original)}
            if rows.dtype.names:
                exact = typed(expected, name, rows.dtype)
                if len(exact) == len(rows):
                    found.update(compare(rows, exact, len(self.input[name]), name))
            elif len(rows) == len(original):
                raw = rows.view("u1").reshape(len(rows),original.shape[1])
                found["mismatched_rows"] = int(np.count_nonzero(np.any(raw != original, axis=1)))
            result[name] = found
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, default=Path("images"))
    p.add_argument("--layout", type=Path, default=Path("layout.h"))
    p.add_argument("--sources", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("publication.json"))
    p.add_argument("--patch", type=Path)
    p.add_argument("--edge", type=Path)
    args = p.parse_args()
    edge = args.edge or args.images/"edge.txt"
    sources = ("fork", "worker", "ordered-in")
    f,w,b = load_images(args.images,args.layout,sources)
    merge = Merge(f,w,b,args.sources,tuple(map(int,edge.read_text().split()))).publish()
    result = dict(aliases=merge.type_aliases, duplicate_effects=merge.duplicate_effects)
    if args.patch:
        result["patch_tables"] = merge.write_patch(args.patch)
        result["patch_bytes"] = args.patch.stat().st_size
    else:
        [a] = load_images(args.images,args.layout,("ordered-out",))
        result["compared"] = merge.compare(a)
        for table,row in result["compared"].items():
            print(table,row.get("mismatched_rows"),row["candidate"],row["ordered"])
    args.out.write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    main()
