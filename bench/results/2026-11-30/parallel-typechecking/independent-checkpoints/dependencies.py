#!/usr/bin/env python3
"""Compare dependency lists by stable IDs and data as well as storage order."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('dump', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()

formats = {33: '<4i', 34: '<i', 35: '<i', 36: '<4q', 37: '<qqi',
           56: '<5q', 57: '<qqi', 64: '<2q', 65: '<3q'}


def read(path):
    data = path.read_bytes()
    tables = {}
    at = 0
    while at < len(data):
        table, count, width = struct.unpack_from('<3q', data, at)
        at += 24
        assert struct.calcsize(formats[table]) == width
        end = at + count * width
        assert end <= len(data)
        tables[table] = tuple(struct.iter_unpack(formats[table], data[at:end]))
        at = end
    return tables


def lists(tables, table, heads):
    rows = tables[table]
    out, bad = {}, {}
    for key, entry in enumerate(tables[heads]):
        index = entry[0]
        if index < 0:
            continue
        chain = []
        seen = set()
        while index >= 0:
            if index >= len(rows) or index in seen:
                bad[key] = index
                break
            seen.add(index)
            row = rows[index]
            chain.append(row[1:-1] if table != 36 else row[:3])
            index = row[-1]
        out[key] = tuple(chain)
    return out, bad


def compare(before, projected, ordered, table, heads):
    bi, bp = lists(before, table, heads)
    pi, pp = lists(projected, table, heads)
    oi, op = lists(ordered, table, heads)
    count = Counter()
    samples = {}
    owners = Counter()
    for key in sorted(set(pi) | set(oi)):
        value, ref, prev = pi.get(key, ()), oi.get(key, ()), bi.get(key, ())
        if value == ref:
            count['exact'] += 1
            continue
        if Counter(value) == Counter(ref):
            issue = 'order'
        elif value == prev:
            issue = 'missed_change'
        elif ref == prev:
            issue = 'extra_change'
        else:
            issue = 'different_change'
        count[issue] += 1
        for parts in (set(value) - set(ref), set(ref) - set(value)):
            for change in parts:
                owners[change[0]] += 1
        sample = samples.setdefault(issue, [])
        if len(sample) < 8:
            sample.append(dict(key=key, before=prev, projected=value, ordered=ref))
    return dict(counts=count, samples=samples, broken=[bp, pp, op],
                differing_leading_values=owners.most_common(12))


before = read(args.dump / 'input.dat')
projected = read(args.dump / 'projected.dat')
ordered = read(args.dump / 'ordered.dat')
results = {
    'lengths': {table: [len(a[table]) for a in (before, projected, ordered)] for table in formats},
    'node_roots': compare(before, projected, ordered, 33, 34),
    'symbol_roots': compare(before, projected, ordered, 33, 35),
    'effects': compare(before, projected, ordered, 36, 37),
    'return_roots': compare(before, projected, ordered, 56, 57),
}
args.output.write_text(json.dumps(results, indent=2) + '\n')
