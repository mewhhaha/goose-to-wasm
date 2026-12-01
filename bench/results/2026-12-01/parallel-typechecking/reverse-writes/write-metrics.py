#!/usr/bin/env python3
"""Compare the append ranges and inherited writes on both sides of a body."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import struct

DOMAINS = ('nodes', 'types', 'symbols', 'scopes', 'tokens', 'text', 'effects',
           'need_frames', 'specializations', 'bindings', 'operators', 'roots',
           'return_roots', 'variables', 'integers', 'binding_work', 'intervals',
           'syntax', 'environments', 'extras', 'need_edges', 'flow')
OWNER_TABLES = (4, 5, 10, 30, 3, 0, 36, 64, 58, 61, 78, 33, 56, 31,
                70, 71, 81, 46, 43, 8, 65, -1)

@dataclass
class Table:
    width: int
    writes: dict
    resize: tuple | None = None
    appended: bytes = b''


@dataclass
class Dump:
    spans: dict
    tables: dict
    program: tuple
    checker: tuple


def read(path):
    data = path.read_bytes()
    offset = 0

    def numbers(count):
        nonlocal offset
        values = struct.unpack_from('<' + 'q' * count, data, offset)
        offset += 8 * count
        return values

    def take(count):
        nonlocal offset
        assert count >= 0 and offset + count <= len(data)
        raw = data[offset:offset + count]
        offset += count
        return raw

    magic, tables, domains, program, checker = numbers(5)
    assert magic == 0x474f4f5345424f44 and domains == len(DOMAINS)
    base, start, end = [numbers(domains) for _ in range(3)]
    result = Dump(dict(zip(DOMAINS, zip(base, start, end), strict=True)), {},
                  (take(program), take(program)), (take(checker), take(checker)))
    while offset < len(data):
        table, row, width = numbers(3)
        assert 0 <= table < tables and width > 0
        record = result.tables.setdefault(table, Table(width, {}))
        assert record.width == width
        if row == -1:
            assert record.resize is None
            before, after = numbers(2)
            record.resize = before, after
            record.appended = take(width * max(after - before, 0))
        else:
            assert row >= 0 and row not in record.writes
            record.writes[row] = take(width), take(width)
    return result


def compare(source, receiver, names):
    output = dict(ownership={key: [source.spans[key], receiver.spans[key]]
                             for key in DOMAINS}, tables={}, scalar={})
    table_domains = dict(zip(OWNER_TABLES, DOMAINS, strict=True))
    for table in sorted(source.tables.keys() | receiver.tables.keys()):
        left = source.tables.get(table)
        right = receiver.tables.get(table)
        width = (left or right).width
        name = names[table]
        record = output['tables'][name] = dict(
            id=table, width=width,
            writes=[len(t.writes) if t else 0 for t in (left, right)],
            resize=[t.resize if t else None for t in (left, right)],
        )
        if left is None or right is None:
            continue
        assert left.width == right.width
        assert len(left.appended) % width == len(right.appended) % width == 0
        record['append_equal_bytes'] = sum(a == b for a, b in zip(left.appended, right.appended))
        paired = left.writes.keys() & right.writes.keys()
        if table in table_domains:
            domain = table_domains[table]
            common = min(source.spans[domain][0], receiver.spans[domain][0])
            record['paired_in_common_prefix'] = sum(row < common for row in paired)
        record['same_raw_row_key'] = len(paired)
        record['same_raw_row_pair'] = sum(left.writes[row] == right.writes[row] for row in paired)
        record['same_raw_row_result'] = sum(left.writes[row][1] == right.writes[row][1] for row in paired)
    for name in ('program', 'checker'):
        output['scalar'][name] = [
            [offset for offset, (a, b) in enumerate(zip(*tapes, strict=True)) if a != b]
            for tapes in (getattr(source, name), getattr(receiver, name))
        ]
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler_source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    names = {int(number): name for name, number in
             re.findall(r'^#define T_([PC]_\w+) (\d+)$', args.compiler_source.read_text(), re.M)}
    runs = [compare(read(Path(f'{prefix}.prepare')), read(Path(f'{prefix}.complete')), names)
            for prefix in args.runs]
    args.output.write_text(json.dumps(runs, indent=2) + '\n')


if __name__ == '__main__':
    main()
