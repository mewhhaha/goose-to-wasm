#!/usr/bin/env python3
"""Describe which live CLI rows to send and how to relocate their IDs."""
import argparse
from pathlib import Path
import struct
import sys


HERE = Path(__file__).resolve().parent.parent
for dirname in ("late-cli-relocation", "late-cli-context"):
    sys.path.insert(0, str(HERE / dirname))
from capture import NODE, accepted_imports, changed_rows, load
from nodes import domains
from payload import FIELDS, fixed_fields, map_id
from project import summary
from tables import SPECS


# Widths come from the frozen generated C. Each row range and patch
# carries coordinates and field types alone. The values come from the child.
TABLES = (
    (0, "text", "P_text"), (1, None, "P_messages"), (3, "tokens", "P_tokens"),
    (5, "types", "P_types"), (8, "extras", "P_node_extras"), (10, "symbols", "P_symbols"),
    (12, None, "P_warnings"), (30, "scopes", "C_scopes"), (31, "variables", "C_variables"),
    (33, "roots", "C_roots"), (36, "effects", "C_effects"), (46, "syntax", "C_syntax_nodes"),
    (50, None, "C_reparse_body_node"), (51, None, "C_reparse_nodes"),
    (56, "returns", "C_return_roots"), (58, "specializations", "C_specializations"),
    (61, "bindings", "C_bindings"), (64, "frames", "C_need_frames"), (65, None, "C_need_edges"),
)
NODE_MAPS = ("nodes", "types", "symbols", "scopes", "tokens")
OTHER_MAPS = ("text", "extras", "variables", "roots", "effects", "syntax", "returns",
              "bindings", "binding_work", "frames", "flow")
PREFIX = {"types", "scopes", "variables"}
I64 = struct.Struct("<q")


def runs(pairs):
    result = []
    for src, dst in pairs:
        if result:
            worker, ordered, size = result[-1]
            if src == worker + size and dst == ordered + size:
                result[-1] = (worker, ordered, size + 1)
                continue
        result.append((src, dst, 1))
    return result


def array(name, kind, values):
    return (f"static const {kind} {name}[] = {{\n" +
            "".join("    {" + ", ".join(map(str, row)) + "},\n" for row in values) + "};\n")


def table_plan(project, table, domain):
    w, p = project.worker, project.ordered
    before, after = w.before[table], w.after[table]
    prior, end = p.before[table], p.after[table]
    assert before.width == after.width == prior.width == end.width
    # Edges are rebuilt from raw edge rows and live call sites. Detached
    # parser indexes share a namespace. Send only the occupied entries.
    if table == 65:
        pairs = [(src, src - before.length) for src in range(before.length, after.length)]
    elif table == 50:
        assert before.length == prior.length == 0 and end.length == after.length
        pairs = [(i, i) for i in range(after.length) if after.row(i) != b"\xff" * before.width]
        assert all(after.row(i) == end.row(i) for i, _ in pairs)
    elif domain is None:
        assert after.length - before.length == end.length - prior.length
        pairs = list(zip(range(before.length, after.length), range(prior.length, end.length), strict=True))
    else:
        pairs = sorted(((s, t) for s, t in project.maps[domain].items()
                        if t is not None and prior.length <= t < end.length), key=lambda x: x[1])
        assert [t for _, t in pairs] == list(range(prior.length, end.length)), table
        assert all(s >= before.length for s, _ in pairs), table
    changes = []
    if domain in PREFIX:
        needed = {i for i, _, _ in changed_rows(prior, end)}
        fields = fixed_fields(domain)
        for source, old, updated in changed_rows(before, after):
            destination = map_id(project, domain, source)
            if destination not in needed:
                continue
            needed.remove(destination)
            mask = sum((old[o:o + r.size] != updated[o:o + r.size]) << bit
                       for bit, (o, r) in enumerate(fields))
            changes.append((source, destination, mask))
        assert not needed, (domain, needed)
    return pairs, changes


def encode(projection):
    w, p = projection.worker, projection.ordered
    lines = ["/* Frozen layout and relocation rules. No checked row bytes. */\n"]
    maps = []
    for domain in OTHER_MAPS:
        first = w.shared[domain]
        values = sorted((s, t) for s, t in projection.maps[domain].items() if s >= first and t is not None)
        table = w.tables[domain]
        limit = w.after[table].length if table >= 0 else max(s for s, _ in values) + 1
        assert max(s for s, _ in values) < limit
        name = f"core_{domain}_map"
        lines.append(array(name, "CliMapRun", runs(values)))
        maps.append((first, limit, name, f"CLI_COUNT({name})", "NULL"))
    names = ", ".join(f"CORE_{name.upper()}" for name in NODE_MAPS + OTHER_MAPS)
    lines.append(f"enum {{ {names} }};\n")
    lines.append(array("core_maps", "CliMap", maps))
    plans, copies, patches, cursor = [], [], [], 0
    for table, domain, name in TABLES:
        before, after, prior, end = w.before[table], w.after[table], p.before[table], p.after[table]
        pairs, changes = table_plan(projection, table, domain)
        segments = runs(pairs)
        plans.append((f"T_{name}", before.width, before.length, after.length, prior.length, end.length,
                      len(copies), len(segments), len(patches), len(changes), len(pairs), cursor))
        copies += segments
        patches += changes
        cursor += before.width * (len(pairs) + 2 * len(changes))
        if domain == "syntax":
            tags = []
            for i, _ in pairs:
                row = NODE.unpack(after.row(i))
                refs = domains(w, row)
                tags.append((int(refs[11] == "nodes") | (int(refs[0] == "tokens") << 1) |
                             (int(refs[13] == "types") << 2) |
                             (int(refs[12] == "tokens" or row[12] >= w.after[w.tables["scopes"]].length) << 3)))
            lines.append("static const uint8_t core_syntax_tags[] = {\n" +
                         "".join("    " + ", ".join(map(str, tags[i:i + 32])) + ",\n"
                                 for i in range(0, len(tags), 32)) + "};\n")
    for domain, widths in SPECS.items():
        if domain in ("edges", "specializations", "symbols"):
            widths = tuple((off, d) for off, d in widths if d != "specializations" and off not in (
                (88,) if domain == "symbols" else ()))
        lines.append(array(f"core_{domain}_refs", "CoreField",
                           [(off, 8, f"CORE_{d.upper()}") for off, d in widths]))
    for domain, widths in FIELDS.items():
        lines.append(array(f"core_{domain}_refs", "CoreField",
                           [(off, rec.size, f"CORE_{d.upper()}") for off, d, rec in widths]))
    for domain in sorted(PREFIX):
        lines.append(array(f"core_{domain}_parts", "CoreField",
                           [(off, rec.size, -1) for off, rec in fixed_fields(domain)]))
    lines.append(array("core_plans", "CorePlan", plans))
    lines.append(array("core_copies", "CliMapRun", copies))
    lines.append(array("core_patches", "CorePatch", patches))
    names = w.after[42].length - w.before[42].length, p.after[42].length - p.before[42].length
    lines.append(f"enum {{ CORE_PACKET_BYTES = {cursor}, CORE_WORKER_NAMES = {names[0]}, "
                 f"CORE_ORDERED_NAMES = {names[1]} }};\n")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    w, p = load(args.capture, "W"), load(args.capture, "P")
    imports = accepted_imports(args.capture.with_suffix(".P.imports"))
    args.output.write_text(summary(w, p, imports, encode))


if __name__ == "__main__":
    main()
