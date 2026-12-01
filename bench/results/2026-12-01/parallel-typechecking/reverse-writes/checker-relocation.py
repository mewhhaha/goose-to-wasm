#!/usr/bin/env python3
"""Check row relocation for durable checker tables beyond the syntax rows."""
import argparse
import json
from pathlib import Path
import runpy
import struct

read = runpy.run_path(str(Path(__file__).with_name('write-metrics.py')))['read']
# Layouts match state_relocate in the pinned native audit. Additional cases
# below cover state that the full checkpoint rebuilds or discards.
SCHEMA = {
    'P_node_extras': (8, 'extras', tuple((offset, 'i', domain) for offset, domain in
                      [(0, 'nodes'), (4, 'nodes'), (8, 'nodes'), (12, 'nodes'),
                       (16, 'types'), (20, 'nodes')])),
    'C_scopes': (30, 'scopes', ((0, 'q', 'scopes'), (8, 'q', 'nodes'),
                  (24, 'q', 'nodes'), (32, 'q', 'scopes'), (40, 'q', 'variables'),
                  *((offset, 'i', 'symbols') for offset in range(62, 78, 4)))),
    'C_variables': (31, 'variables', ((0, 'q', 'symbols'), (12, 'q', 'types'),
                     (20, 'q', 'variables'), (28, 'q', 'tokens'), (36, 'q', 'tokens'),
                     (44, 'q', 'symbols'), (52, 'q', 'tokens'), (60, 'q', 'flow'),
                     (68, 'q', 'flow'))),
    'C_variable_lookup': (32, 'symbols', ((0, 'q', 'variables'),)),
    'C_root_nodes': (34, 'nodes', ((0, 'i', 'roots'),)),
    'C_root_symbols': (35, 'symbols', ((0, 'i', 'roots'),)),
    'C_effect_lists': (37, 'nodes', ((0, 'q', 'effects'), (8, 'q', 'effects'))),
    'C_reparse_body_tok': (49, 'nodes', ((0, 'i', 'tokens'),)),
    'C_node_nonnegative': (55, 'nodes', ((0, 'q', 'symbols'),)),
    'C_return_root_lists': (57, 'nodes', ((0, 'q', 'return_roots'), (8, 'q', 'return_roots'))),
    'C_need_frames': (64, 'need_frames', ((0, 'q', 'nodes'), (8, 'q', 'need_frames'))),
    'C_need_edges': (65, 'need_edges', ((0, 'q', 'nodes'), (8, 'q', 'tokens'),
                       (16, 'q', 'need_frames'))),
    'C_integer_work': (70, 'integers', ((8, 'q', 'integers'),)),
    'C_binding_work': (71, 'binding_work', ((0, 'q', 'nodes'), (8, 'q', 'types'),
                         (16, 'q', 'binding_work'))),
    'C_narrowed_variables': (75, None, ((0, 'q', 'variables'),)),
}


def move_id(value, domain, source, receiver):
    _, begin, end = source.spans[domain]
    if begin <= value < end:
        return receiver.spans[domain][1] + value - begin
    return value


def move(row, fields, source, receiver):
    result = bytearray(row)
    for offset, kind, domain in fields:
        value, = struct.unpack_from('<' + kind, row, offset)
        struct.pack_into('<' + kind, result, offset, move_id(value, domain, source, receiver))
    return bytes(result)


# The first imported need frame points to the receiver's active caller.
# This offset is for the pinned C compiler layout.
NEED_PATH = 369
DENSE_DEFAULT = {
    'C_variable_lookup': -1, 'C_root_nodes': -1, 'C_root_symbols': -1,
    'C_node_nonnegative': -2,
}


def compare(prefix):
    source, receiver = [read(Path(f'{prefix}.{side}')) for side in ('prepare', 'complete')]
    result = {}
    for name, (table, domain, fields) in SCHEMA.items():
        a = source.tables[table]
        b = receiver.tables[table]
        assert a.width == b.width
        width = a.width
        joined = dict(writes=[len(a.writes), len(b.writes)], inherited_equal=0,
                      inherited_equal_after_relocation=0, inherited_same_key=0)
        bias = 9 if name == 'C_root_symbols' else 0
        for key, (before, after) in a.writes.items():
            dest = move_id(key - bias, domain, source, receiver) + bias if domain is not None else key
            if (pair := b.writes.get(dest)) is None:
                continue
            joined['inherited_same_key'] += 1
            joined['inherited_equal'] += before == pair[0]
            joined['inherited_equal_after_relocation'] += move(after, fields, source, receiver) == pair[1]

        if a.resize and b.resize:
            # Independent append-only pools must begin at their recorded
            # length. Dense index tails can begin earlier than the object
            # range they index, so compare them by translated row key.
            first_a, end_a = a.resize
            first_b, end_b = b.resize
            joined['appended'] = [max(end_a - first_a, 0), max(end_b - first_b, 0)]
            joined['appended_keys_match'] = 0
            joined['appended_rows_match'] = 0
            fixed_source, seen = [], set()
            for key in range(first_a, end_a):
                dest = move_id(key - bias, domain, source, receiver) + bias if domain is not None else key
                aa = (key - first_a) * width
                row = a.appended[aa:aa + width]
                if not first_b <= dest < end_b:
                    fixed_source.append(int.from_bytes(row, 'little', signed=True))
                    continue
                joined['appended_keys_match'] += 1
                seen.add(dest)
                moved = move(row, fields, source, receiver)
                if name == 'C_need_frames' and key == first_a:
                    source_path, = struct.unpack_from('<q', source.checker[0], NEED_PATH)
                    receiver_path, = struct.unpack_from('<q', receiver.checker[0], NEED_PATH)
                    assert struct.unpack_from('<q', row, 8)[0] == source_path
                    moved = moved[:8] + struct.pack('<q', receiver_path)
                bb = (dest - first_b) * width
                joined['appended_rows_match'] += moved == b.appended[bb:bb + width]
            if name in DENSE_DEFAULT:
                extra = [int.from_bytes(b.appended[(i - first_b) * width:(i - first_b + 1) * width],
                                        'little', signed=True)
                         for i in range(first_b, end_b) if i not in seen]
                joined['unmatched_source_defaults'] = sum(v == DENSE_DEFAULT[name] for v in fixed_source)
                joined['unmatched_receiver_defaults'] = sum(v == DENSE_DEFAULT[name] for v in extra)
        result[name] = joined
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    reports = [compare(prefix) for prefix in args.runs]
    assert all(report == reports[0] for report in reports)
    args.output.write_text(json.dumps(reports[0], indent=2) + '\n')


if __name__ == '__main__':
    main()
