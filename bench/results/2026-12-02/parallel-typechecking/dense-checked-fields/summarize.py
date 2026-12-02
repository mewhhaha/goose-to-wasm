#!/usr/bin/env python3
"""Compare join timing within the matched cold-build rounds."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


report = Path(sys.argv[1])
helpers = Path(sys.argv[2])
paired_stats = runpy.run_path(str(helpers))['paired_stats']
data = json.loads(report.read_text())
arms = defaultdict(dict)
for row in data['rows']:
    assert row['success'] and row['returncode'] == 0, row
    assert row['output'] == data['expected']['wasm'] and row['warnings'] == data['expected']['warnings'], row
    installed = row['arm'] not in ('ordinary', 'ordinary-reference')
    assert row['compile_installed'] == installed
    assert row['checkpoints'] == ([[0, 1028193, 1], [1, 1037136, 1]] if installed else [])
    fields = {k.removesuffix('_ns'): v for k, v in row.items()
              if k in ('wall_ns', 'pure_check_ns', 'lifetime_ns')}
    if installed:
        for name, packet in zip(('compile', 'initOpen', 'complete'), row['packets'], strict=True):
            fields[f'{name}_dirty_pages'] = packet[1]
            fields[f'{name}_worker_check'] = packet[6]
            fields[f'{name}_pack'] = packet[7]
            fields[f'{name}_ready'] = packet[-1]
    assert row['round'] not in arms[row['arm']], row
    arms[row['arm']][row['round']] = fields

with gzip.open(report.with_suffix('.log.gz'), 'rt') as log:
    for line in log:
        fields = line.split()
        if not fields:
            continue
        tag = fields[0]
        if tag == 'RUN':
            record = arms[fields[1]][int(fields[4])]
            checkpoint = 'compile'
        elif tag == 'LIVE_COMBINED_COMPILE_INSTALLED':
            checkpoint = 'initOpen'
        elif tag == 'LIVE_STATE_INSTALLED':
            checkpoint = 'complete'
        elif tag == 'LIVE_MERGE_PART':
            phase = 'row_write' if fields[2] == 'rows' else fields[2]
            part = f'{checkpoint}_{phase}'
            record[part] = record.get(part, 0) + int(fields[4])
        elif tag == 'NATIVE_OWNERSHIP':
            for i, part in enumerate(('worker_keys', 'ordered_keys', 'match', 'maps', 'ownership_ready'), 5):
                record[f'{checkpoint}_{part}'] = int(fields[i])
        elif tag == 'LIVE_NODE_DIRECTORY':
            record[f'{checkpoint}_directory'] = int(fields[-1])
        elif tag == 'LIVE_JOIN_PUBLISH':
            record[f'{checkpoint}_publish_choices'] = int(fields[-1])
        elif tag == 'LIVE_CHECKPOINT_SPAN':
            part = fields[1]
            if part in ('prefix', 'join') and part in record:
                record[f'compile_{part}'] = record[part]
            record[part] = int(fields[2])
        elif tag == 'LIVE_DENSE_FIELDS_BEGIN':
            record['dense_init'] = int(fields[-1])
            record['dense_bytes'] = int(fields[2])
        elif tag == 'LIVE_DENSE_FIELDS_END':
            record['dense_materialize'] = int(fields[-1])
            record['dense_rows'] = int(fields[1])
        elif tag == 'LIVE_DENSE_FIELDS_FUSED':
            record['dense_fused_pack'] = int(fields[-1])
            record['dense_rows'] = int(fields[1])
            record['dense_only_rows'] = int(fields[2])
            record['dense_syntax_pages'] = int(fields[3])
            record['dense_avoided_pages'] = int(fields[4])
        elif tag == 'LIVE_DENSE_GUARDED_INPUT':
            record['dense_kept_pages'] = int(fields[1])
        elif tag == 'LIVE_DUAL_SNAPSHOT':
            record.setdefault('coordinator_first_image', int(fields[1]))
        elif tag == 'LIVE_PREFIX_PART' and fields[1] == 'launch_setup':
            record['later_pair_launch_setup'] = int(fields[2])
results = {}
for arm, rows in arms.items():
    for row in rows.values():
        if 'compile_prefix' in row and 'compile_join' in row:
            row['compile_through_return'] = row['compile_prefix'] + row['compile_join']
        if 'prefix' in row and 'join' in row:
            row['through_complete'] = row['prefix'] + row['join']
    keys = set.intersection(*(set(row) for row in rows.values()))
    results[arm] = output = {'rounds': len(rows), 'medians_ms': {}}
    counts = {key for key in keys if key.endswith(('_rows', '_pages', '_bytes'))}
    if counts:
        output['counts'] = {key: median(row[key] for row in rows.values()) for key in sorted(counts)}
    keys -= counts
    for key in sorted(keys):
        output['medians_ms'][key] = round(median(row[key] for row in rows.values()) / 1e6, 3)
    for name in ('ordinary', 'ordinary-reference', 'install', 'install-dense-inherited'):
        if name == arm or name not in arms:
            continue
        reference = arms[name]
        assert reference.keys() == rows.keys()
        common = keys & set.intersection(*(set(row) for row in reference.values()))
        output[f'vs_{name}'] = {
            key: paired_stats([(row[key] - reference[index][key]) / 1e6 for index, row in rows.items()])
            for key in sorted(common)
        }
print(json.dumps(results, indent=2))
