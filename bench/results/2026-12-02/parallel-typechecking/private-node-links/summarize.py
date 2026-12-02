#!/usr/bin/env python3
"""Verify each arm and compare the copy and publication work in matched rounds."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


report, helper = map(Path, sys.argv[1:])
paired_stats = runpy.run_path(str(helper))['paired_stats']
data = json.loads(report.read_text())
arms = defaultdict(dict)
for row in data['rows']:
    assert row['success'] and row['returncode'] == 0, row
    assert row['output'] == data['expected']['wasm'] and row['warnings'] == data['expected']['warnings'], row
    installed = row['arm'] != 'ordinary'
    assert row['compile_installed'] == installed, row
    assert row['checkpoints'] == ([[0, 1028193, 1], [1, 1037136, 1]] if installed else []), row
    record = {k.removesuffix('_ns') + '_ms': v / 1e6 for k, v in row.items()
              if k in ('wall_ns', 'pure_check_ns', 'lifetime_ns')}
    if installed:
        for name, packet in zip(('compile', 'initOpen', 'complete'), row['packets'], strict=True):
            record[f'{name}_packet_bytes'], record[f'{name}_saved_pages'], record[f'{name}_faults'] = packet[:3]
            for field, raw in zip(('protection_start', 'protect', 'check', 'pack', 'ready'), packet[4:]):
                record[f'{name}_{field}_ms'] = raw / 1e6
    assert row['round'] not in arms[row['arm']], row
    arms[row['arm']][row['round']] = record

with gzip.open(report.with_suffix('.log.gz'), 'rt') as log:
    for line in log:
        fields = line.split()
        if not fields:
            continue
        tag, *fields = fields
        if tag == 'RUN':
            record = arms[fields[0]][int(fields[3])]
        elif tag == 'LIVE_DUAL_SNAPSHOT':
            record.setdefault('compile_stage_ms', int(fields[0]) / 1e6)
        elif tag == 'LIVE_HYBRID_COPIED':
            record.setdefault('compile_copied_pages', int(fields[0]))
        elif tag == 'LIVE_CHECKPOINT_SPAN':
            key = fields[0] + '_ms'
            if key in ('prefix_ms', 'join_ms') and key in record:
                record['compile_' + key] = record[key]
            record[key] = int(fields[1]) / 1e6
        elif tag == 'LIVE_DENSE_FIELDS_FUSED':
            for key, raw in zip(('dense_node_rows', 'dense_private_rows', 'dense_syntax_pages',
                                 'dense_private_only_pages'), fields[:4]):
                record[key] = int(raw)
            record['dense_pack_ms'] = int(fields[4]) / 1e6
        elif tag == 'LIVE_DENSE_FIELDS_BEGIN':
            record['dense_capacity_bytes'] = int(fields[1])
            record['dense_init_ms'] = int(fields[2]) / 1e6

results = {}
for arm, rounds in arms.items():
    for record in rounds.values():
        if 'compile_prefix_ms' in record and 'compile_join_ms' in record:
            record['compile_return_ms'] = record['compile_prefix_ms'] + record['compile_join_ms']
        if 'prefix_ms' in record and 'join_ms' in record:
            record['through_complete_ms'] = record['prefix_ms'] + record['join_ms']
    common = set.intersection(*(set(record) for record in rounds.values()))
    item = results[arm] = {'rounds': len(rounds), 'medians': {
        k: round(median(record[k] for record in rounds.values()), 3) for k in sorted(common)
    }}
    for name in ('ordinary', 'install', 'install-old-fields', 'install-mirror'):
        if name == arm or name not in arms:
            continue
        baseline = arms[name]
        assert rounds.keys() == baseline.keys()
        keys = common & set.intersection(*(set(record) for record in baseline.values()))
        item[f'vs_{name}'] = {
            key: paired_stats([record[key] - baseline[index][key] for index, record in rounds.items()])
            for key in sorted(keys) if key.endswith('_ms')
        }
print(json.dumps(results, indent=2))
