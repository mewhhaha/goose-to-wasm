#!/usr/bin/env python3
"""Use a default row and sparse exceptions for fixed append-only plan blocks."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct


def compact(data):
    magic, inputs, outputs, domains = struct.unpack_from("<4q", data)
    assert magic == 0x474F4F5345504C31
    boundary_words = 2 * domains + 6
    header_words = 4 + 2 * boundary_words
    output_words = header_words + 9 * inputs + 1
    index_words = output_words + 9 * outputs
    index = list(struct.unpack_from(f"<{index_words}q", data))
    payload = memoryview(data)[8 * index_words:]
    encoded = bytearray()
    compacted = []

    def at(value):
        offset = len(encoded)
        encoded.extend(value)
        return offset

    for boundary in range(2):
        first = 4 + boundary * boundary_words + 2 * domains
        for object_at in (first, first + 3):
            size, before, after = index[object_at:object_at + 3]
            index[object_at + 1] = at(payload[before:before + size])
            index[object_at + 2] = at(payload[after:after + size])
    for first, count, ordered in ((header_words, inputs, False), (output_words, outputs, True)):
        for i in range(count):
            entry = first + i * 9
            table, _, width, rows, _, end, before, after, source = index[entry:entry + 9]
            size = rows * width
            if before >= 0:
                index[entry + 6] = at(payload[before:before + size])
            raw = payload[after:after + size]
            assert len(raw) == size
            if ordered and source == -1 and end >= 0 and size >= 64 * 1024:
                values = [bytes(raw[at:at + width]) for at in range(0, size, width)]
                default, total = Counter(values).most_common(1)[0]
                exceptions = rows - total
                packed = width + 8 + exceptions * (8 + width)
                if packed < size // 4:
                    index[entry + 8] = -2
                    index[entry + 7] = at(default + struct.pack("<q", exceptions))
                    for row, value in enumerate(values):
                        if value != default:
                            encoded.extend(struct.pack("<q", row) + value)
                    compacted.append(dict(table=table, rows=rows, exceptions=exceptions, bytes=size, encoded_bytes=packed))
                    continue
            index[entry + 7] = at(raw)
    return struct.pack(f"<{index_words}q", *index) + encoded, compacted


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    raw = args.plan.read_bytes()
    packed, rows = compact(raw)
    args.out.write_bytes(packed)
    args.report.write_text(json.dumps(dict(plan_bytes=len(raw), packed_bytes=len(packed), defaults=rows),
                                      indent=2) + "\n")


if __name__ == "__main__":
    main()
