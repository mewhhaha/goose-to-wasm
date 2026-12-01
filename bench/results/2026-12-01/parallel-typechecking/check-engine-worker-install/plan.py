#!/usr/bin/env python3
"""Encode a guarded transfer for one pinned body and two captured checker images."""
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
import runpy
import struct
import sys


reader, prefix, output = map(Path, sys.argv[1:])
load = runpy.run_path(str(reader))['read']
ordered, worker = [load(Path(f'{prefix}.{side}')) for side in ('ordered', 'worker')]


@dataclass
class Block:
    table: int
    row: int
    width: int
    count: int
    before: bytes
    after: bytes
    grow_from: int = -1
    grow_to: int = -1


def blocks(tape):
    out = []
    for number, table in sorted(tape.tables.items()):
        for _, seq in groupby(enumerate(sorted(table.writes)), lambda item: item[1]-item[0]):
            rows = [row for _, row in seq]
            before, after = [b''.join(table.writes[row][i] for row in rows) for i in range(2)]
            out.append(Block(number, rows[0], table.width, len(rows), before, after))
        if table.resize:
            begin, end = table.resize
            assert end > begin
            out.append(Block(number, begin, table.width, end-begin, b'', table.appended, begin, end))
    return out


# Map corresponding output blocks by table and domain position. Frozen
# relocation bytes are the XOR of captured outputs at those positions.
inputs = blocks(worker)
outputs = blocks(ordered)
indices = {}
for i, row in enumerate(inputs):
    key = row.table, row.count, row.grow_from >= 0
    indices.setdefault(key, []).append(i)
source_for = []
used = set()
for row in outputs:
    candidates = [i for i in indices.get((row.table, row.count, row.grow_from >= 0), ()) if i not in used]
    if row.grow_from < 0:
        exact = [i for i in candidates if inputs[i].row == row.row]
        if exact:
            candidates = exact
        elif len(candidates) != 1:
            candidates = []
    source = candidates[0] if candidates else -1
    source_for.append(source)
    if source >= 0:
        used.add(source)

packed = bytearray()
data = bytearray()


def numbers(*items):
    packed.extend(struct.pack(f'<{len(items)}q', *items))


def at(value):
    offset = len(data)
    data.extend(value)
    return offset


numbers(0x474f4f5345504c31, len(inputs), len(outputs), 22)
for role in (worker, ordered):
    for col in (1, 2):
        numbers(*(span[col] for span in role.spans.values()))
    for image in (role.program, role.checker):
        numbers(len(image[0]), at(image[0]), at(image[1]))
written = 0
for row in inputs:
    numbers(row.table, row.row, row.width, row.count, row.grow_from, row.grow_to,
            at(row.before) if row.before else -1, at(row.after), written)
    written += len(row.after)
numbers(written)
projected = 0
unchanged = 0
for row, source in zip(outputs, source_for, strict=True):
    after = row.after
    if source >= 0:
        predecessor = inputs[source].after
        after = bytes(a ^ b for a, b in zip(after, predecessor, strict=True))
        projected += len(after)
        unchanged += after.count(0)
    numbers(row.table, row.row, row.width, row.count, row.grow_from, row.grow_to,
            at(row.before) if row.before else -1, at(after), source)
output.write_bytes(packed + data)
print(f'{len(inputs)} worker blocks, {len(outputs)} coordinator blocks, {written} live bytes')
print(f'{projected} bytes combine live and relocation data, {unchanged} transfer unchanged')
print(f'{sum(len(b.after) for b in outputs)-projected} coordinator-specific bytes')
