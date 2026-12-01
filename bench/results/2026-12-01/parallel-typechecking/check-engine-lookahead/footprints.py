#!/usr/bin/env python3
"""Compare writes from a warmed ordered body and the parallel worker."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import struct


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('reader', type=Path)
parser.add_argument('prefix', type=Path, nargs='+')
args = parser.parse_args()
utilities = runpy.run_path(str(args.reader))
names = {int(number): name for name, number in
         re.findall(r'^#define T_([PC]_\w+) (\d+)$', args.source.read_text(), re.M)}


def identity(row, span):
    base, begin, end = span
    if row < base:
        return 'inherited', row
    if begin <= row < end:
        return 'body', row - begin
    return 'prefix', row - begin


def effects(tape):
    raw = tape.tables[36].appended
    result = Counter()
    for function, root, kind, next_effect in struct.iter_unpack('<qqqq', raw):
        result[identity(function, tape.spans['nodes']),
               identity(root, tape.spans['symbols']), kind] += 1
    return result


output = {}
for path in args.prefix:
    ordinary, worker = (utilities['read'](path.with_suffix(path.suffix + '.' + side))
                        for side in ('ordered', 'worker'))
    summary = utilities['compare'](ordinary, worker, names)
    a, b = ordinary.tables[4].writes, worker.tables[4].writes
    summary['common_node_preimages'] = sum(a[i][0] == b[i][0] for i in a.keys() & b.keys())
    left, right = effects(ordinary), effects(worker)
    summary['unpaired_normalized_effects'] = [
        [dict(function=key[0], root=key[1], kind=key[2], count=count)
         for key, count in sorted(unmatched.items())]
        for unmatched in (left - right, right - left)
    ]
    table = 31
    summary['variables'] = [
        [dict(row=row, symbol=struct.unpack_from('<q', before)[0],
              changed=[i for i, (x, y) in enumerate(zip(before, after, strict=True)) if x != y])
         for row, (before, after) in branch.tables[table].writes.items()
         if row < branch.spans['variables'][0] and row not in other.tables[table].writes]
        for branch, other in ((ordinary, worker), (worker, ordinary))
    ]
    output[path.name] = summary
print(json.dumps(output, indent=2))
