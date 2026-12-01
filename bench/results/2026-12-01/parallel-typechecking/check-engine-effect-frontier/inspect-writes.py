#!/usr/bin/env python3
"""Distinguish semantic variable writes from inherited flow tags in a body pair."""
from collections import Counter
from functools import partial
import json
from pathlib import Path
import runpy
import struct
import sys


reader = runpy.run_path(sys.argv[1])['read']
# The packed CheckVariable ends with seen and seen_at, both i64.
flow_tag_offset = 68


def changed(row):
    return [i for i, (a, b) in enumerate(zip(*row, strict=True)) if a != b]


def position(row, spans, kind):
    base, begin, end = spans[kind]
    if row < base:
        return 'inherited', row
    if begin <= row < end:
        return 'body', row - begin
    return 'prefix', row - begin


def effect_counts(branch, include_prefix):
    effect_rows = struct.iter_unpack('<qqqq', branch.tables[36].appended)
    identify = partial(position, spans=branch.spans)
    counts = Counter()
    for fn, root, kind, _ in effect_rows:
        function_key = identify(fn, kind='nodes')
        root_key = identify(root, kind='symbols')
        if include_prefix or all(key[0] != 'prefix' for key in (function_key, root_key)):
            counts[(function_key, root_key, kind)] += 1
    return counts


out = {}
for prefix in map(Path, sys.argv[2:]):
    ordered, worker = [reader(Path(f'{prefix}.{side}')) for side in ('ordered', 'worker')]
    role_reports = []
    for branch, other in ((ordered, worker), (worker, ordered)):
        variables, other_variables = [tape.tables[31].writes for tape in (branch, other)]
        base, start, _ = branch.spans['variables']
        _, other_start, _ = other.spans['variables']
        differing_writes = [dict(row=row, offsets=changed(pair)) for row, pair in variables.items()
                            if (row if row < base else row - start + other_start) not in other_variables]
        if 14 in branch.tables:
            builtins = {}
            for i, pair in branch.tables[14].writes.items():
                before, after = [struct.unpack('<q', x)[0] for x in pair]
                builtins[i] = dict(before=before, after=position(after, branch.spans, 'symbols'))
        else:
            builtins = {}
        effect_full = effect_counts(branch, True) - effect_counts(other, True)
        effect_resolved = effect_counts(branch, False) - effect_counts(other, False)
        role_reports.append(dict(unmatched_variable_rows=differing_writes,
                                 flow_tag_only=sum(all(i >= flow_tag_offset for i in item['offsets'])
                                                   for item in differing_writes),
                                 builtin_symbol_writes=builtins,
                                 unpaired_effects=effect_full.total(),
                                 unpaired_without_prefix_ids=effect_resolved.total()))
    out[prefix.name] = dict(ordered=role_reports[0], worker=role_reports[1])
print(json.dumps(out, indent=2))
