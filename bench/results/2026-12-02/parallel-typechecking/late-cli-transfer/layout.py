#!/usr/bin/env python3
"""Emit a frozen relocation layout containing row coordinates and field masks."""
import argparse
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "late-cli-relocation"))
from capture import NODE, accepted_imports, changed_rows, load
from nodes import domains
from project import summary


DOMAINS = ("nodes", "types", "symbols", "scopes", "tokens")


def runs(mapping):
    """Compress consecutive worker and ordered IDs that have the same shift."""
    result = []
    for source, target in sorted(mapping.items()):
        if target is None:
            continue
        if result:
            first, final, count = result[-1]
            if source == first + count and target == final + count:
                result[-1] = first, final, count + 1
                continue
        result.append((source, target, 1))
    return result


def emit_array(name, typ, values):
    return [f"static const {typ} {name}[] = {{",
            *(f"    {{{', '.join(map(str, row))}}}," for row in values), "};"]


def raw_tag_arrays(w, p, patches, appends):
    nodes = w.tables["nodes"]

    def tags(record, old=False):
        row = NODE.unpack(record)
        refs = domains(w, row)
        scope_token = refs[12] == "tokens" or (
            old and max(w.count("scopes"), p.count("scopes")) <= row[12] < w.shared["tokens"])
        return ((refs[11] == "nodes") | ((refs[0] == "tokens") << 1) |
                ((refs[13] == "types") << 2) | (scope_token << 3))

    pred = [tags(w.before[nodes].row(i), old=True) for i, _, _ in patches]
    after = [tags(w.after[nodes].row(i)) for i, _, _ in patches]
    tail = [None] * sum(n for _, _, n in appends)
    for worker, ordered, n in appends:
        start = ordered - p.count("nodes")
        tail[start:start + n] = [tags(w.after[nodes].row(worker + i)) for i in range(n)]
    assert None not in tail
    return {"cli_before_tags": pred, "cli_after_tags": after, "cli_append_tags": tail}


def plan(projection, raw=False):
    w, p = projection.worker, projection.ordered
    p_before, p_after = p.before[p.tables["nodes"]], p.after[p.tables["nodes"]]
    w_before, w_after = w.before[w.tables["nodes"]], w.after[w.tables["nodes"]]
    edits = {}
    for i, a, b in changed_rows(w_before, w_after):
        j = i if i < w.shared["nodes"] else projection.maps["nodes"].get(i)
        if j is not None and j < p_before.length:
            assert j not in edits
            old, new = NODE.unpack(a), NODE.unpack(b)
            fields = sum(1 << k for k, (l, r) in enumerate(zip(old, new, strict=True)) if l != r)
            edits[j] = i, fields
    patches = []
    for i, _, _ in changed_rows(p_before, p_after):
        source, fields = edits[i]
        patches.append((source, i, fields))
    appends = runs({i: j for i, j in projection.maps["nodes"].items() if j is not None and j >= p_before.length})
    assert sum(count for _, _, count in appends) == p_after.length - p_before.length
    declarations = ["/* The layout carries IDs, extents and masks. It contains no checked row bytes. */"]
    declarations.extend(emit_array("cli_patch_plan", "CliPatchPlan", patches))
    declarations.extend(emit_array("cli_append_plan", "CliMapRun", appends))
    for domain in DOMAINS:
        entries = runs({i: j for i, j in projection.maps[domain].items() if i >= w.shared[domain]})
        assert entries
        declarations.extend(emit_array(f"cli_{domain}_plan", "CliMapRun", entries))
    declarations.append("static CliMap cli_node_maps[] = {")
    for d in DOMAINS:
        array = f"cli_{d}_plan"
        declarations.append(f"    {{{w.shared[d]}, {w.after[w.tables[d]].length}, {array}, CLI_COUNT({array}), NULL}},")
    declarations.append("};")
    window = {side: cap.context["entry"] for side, cap in (("ordered", p), ("worker", w))}
    declarations.extend([
        f"enum {{ CLI_ORDERED_FIRST = {p_before.length}, CLI_ORDERED_LIMIT = {p_after.length},",
        f"       CLI_WORKER_FIRST = {w_before.length}, CLI_WORKER_LIMIT = {w_after.length},",
        f"       CLI_ORDERED_OWNER = {window['ordered']['owner']}, CLI_ORDERED_PATH = {window['ordered']['path']},",
        f"       CLI_WORKER_OWNER = {window['worker']['owner']}, CLI_WORKER_PATH = {window['worker']['path']},",
        f"       CLI_WORKER_SCOPES = {w.count('scopes')}, CLI_ORDERED_SCOPES = {p.count('scopes')} }};",
    ])
    if raw:
        for name, values in raw_tag_arrays(w, p, patches, appends).items():
            declarations.append(f"static const uint8_t {name}[] = {{")
            for i in range(0, len(values), 32):
                declarations.append("    " + ", ".join(map(str, values[i:i + 32])) + ",")
            declarations.append("};")
    return "\n".join(declarations) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    w, p = load(args.prefix, "W"), load(args.prefix, "P")
    imports = accepted_imports(args.prefix.with_suffix(".P.imports"))
    args.output.write_text(summary(w, p, imports, lambda proj: plan(proj, args.raw)))


if __name__ == "__main__":
    main()
