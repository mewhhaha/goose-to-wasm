#!/usr/bin/env python3
"""Publish the worker blocks the relocation actually consumes."""
from pathlib import Path
import struct
import sys


source, target = map(Path, sys.argv[1:])
raw = source.read_bytes()
magic, n, m, domains = struct.unpack_from('<4q', raw)
boundaries = 2 * (2 * domains + 6)
header = struct.unpack_from(f'<{boundaries}q', raw, 32)
start = 32 + 8 * boundaries
worker = list(struct.iter_unpack('<9q', raw[start:start + 72*n]))
start += 72*n
old_bytes, = struct.unpack_from('<q', raw, start)
start += 8
ordered = list(struct.iter_unpack('<9q', raw[start:start + 72*m]))
references = {row[8] for row in ordered if row[8] >= 0}
assert references and max(references) < len(worker)
data = memoryview(raw)[start + 72*m:]
new_data = bytearray()


def piece(offset, count):
    if offset < 0:
        return -1
    assert offset + count <= len(data)
    pos = len(new_data)
    new_data.extend(data[offset:offset+count])
    return pos


new_header = list(header)
for boundary in (0, boundaries//2):
    for i in (boundary+2*domains, boundary+2*domains+3):
        size, before, after = header[i:i+3]
        new_header[i+1:i+3] = piece(before, size), piece(after, size)


def block(row, ref):
    size = row[2]*row[3]
    return struct.pack('<9q', *row[:6], piece(row[6], size), piece(row[7], size), ref)


output = bytearray(struct.pack('<4q', magic, len(references), m, domains))
output.extend(struct.pack(f'<{boundaries}q', *new_header))
compact, mapping = 0, {}
for i in sorted(references):
    row = worker[i]
    mapping[i] = len(mapping)
    output.extend(block(row, compact))
    compact += row[2]*row[3]
output.extend(struct.pack('<q', compact))
for row in ordered:
    output.extend(block(row, mapping.get(row[8], -1)))
output.extend(new_data)
target.write_bytes(output)
print(f'Publish {compact} of {old_bytes} captured worker bytes from {len(references)} of {n} blocks')
