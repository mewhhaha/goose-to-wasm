#!/usr/bin/env python3
"""Measure the ordered effectHeaders body before the previous launch cut."""
import argparse
import gzip
import json
from pathlib import Path


NAMES = {229338: 'effectHeaders', 546908: 'lower', 660668: 'compile'}


def intervals(path):
    offsets = [0]
    marks, bodies = [], {}
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            tag, *fields = line.split()
            if tag == 'CHECK_REGION':
                offsets.append(offsets[-1] + int(fields[3]))
            elif tag == 'CHECK_MARK':
                marks.append(tuple(map(int, fields)))
    groups = {}
    for index, kind, body, _, fn, _ in marks:
        if kind == 1:
            bodies[body] = fn
        if kind not in (1, 2):
            continue
        fn = bodies[body]
        if fn in NAMES:
            phase = groups.setdefault(NAMES[fn], {})
            phase['start_ms' if kind == 1 else 'end_ms'] = offsets[index] / 1e6
    for phase in groups.values():
        phase['elapsed_ms'] = phase['end_ms'] - phase['start_ms']
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('traces', type=Path, nargs='+')
    args = parser.parse_args()
    result = {path.name: intervals(path) for path in args.traces}
    args.out.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
