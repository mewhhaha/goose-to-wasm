#!/usr/bin/env python3
"""Locate raw worker slots needed to restore the ordered reference indexes."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys


HERE = Path(__file__).resolve().parent.parent
for dirname in ("late-cli-relocation", "late-cli-context"):
    sys.path.insert(0, str(HERE / dirname))
from capture import accepted_imports, load
from indexes import changed_or_new
from payload import map_id
from project import summary


INDEXES = (
    (32, "C_variable_lookup", "symbols", 0, "variables", -1),
    (34, "C_root_nodes", "nodes", 0, "roots", -1),
    (35, "C_root_symbols", "symbols", 9, "roots", -1),
    (47, "C_syntax_lookup", "nodes", 0, "syntax", -1),
    (49, "C_reparse_body_tok", "nodes", 0, "tokens", -1),
    (55, "C_node_nonnegative", "nodes", 0, "symbols", -2),
)


def encode(projection):
    w, p = projection.worker, projection.ordered
    entries = []
    lines = ["/* Frozen slot layout with no checked values. */", "static const InstallIndexPlan cli_indexes[] = {"]
    for i, label, key, bias, domain, default in INDEXES:
        wb, wa, pb, pa = w.before[i], w.after[i], p.before[i], p.after[i]
        width = wa.width
        assert width in (4, 8)
        record = struct.Struct("<i" if width == 4 else "<q")
        indices = {}
        for source, (value,) in changed_or_new(wb, wa, record, (default,)):
            index = map_id(projection, key, source - bias)
            resolved = map_id(projection, domain, value)
            if index is not None and resolved is not None:
                indices[index + bias] = (source, resolved)
        actual = dict(changed_or_new(pb, pa, record, (default,)))
        # Preserve only writes that change the ordered row. The other
        # projected writes agree with entry or the initialized tail.
        needed = {slot: (src, value) for slot, (src, value) in indices.items()
                  if (pb.read(record, slot)[0] if slot < pb.length else default) != value}
        assert {k: v for k, (_, v) in needed.items()} == {k: v[0] for k, v in actual.items()}, label
        lines.append(f"    {{T_{label}, {width}, {wa.length}, {pb.length}, {pa.length}, CORE_{domain.upper()}, "
                     f"{default}, {len(entries)}, {len(needed)}}},")
        entries.extend((src, dst) for dst, (src, _) in sorted(needed.items()))
    lines += ["};", "static const InstallIndexRow cli_index_rows[] = {"]
    lines.extend(f"    {{{src}, {dst}}}," for src, dst in entries)
    lines += ["};", f"enum {{ CLI_INDEX_ROWS = {len(entries)} }};", ""]
    # Fingerprint source bytes in import order, independently of absolute paths.
    lines.append("static const InstallSource cli_input_sources[] = {")
    src, txt = p.before[2], p.before[0]
    assert src.width == 65
    for n in range(src.length):
        row = src.row(n)
        first, length = struct.unpack_from("<qq", row, 16)
        assert 0 <= first <= first + length <= txt.length
        data = txt.data[txt.offset + first:txt.offset + first + length]
        digest = hashlib.sha256(data).digest()
        words = ", ".join(f"0x{x:08x}U" for x in struct.unpack(">8I", digest))
        lines.append(f"    {{{length}, {row[64]}, {{{words}}}}},")
    lines += ["};", ""]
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
