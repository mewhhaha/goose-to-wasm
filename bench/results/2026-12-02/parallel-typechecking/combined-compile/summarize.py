#!/usr/bin/env python3
"""Verify cold arms and compare their wall, phase and readiness medians."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired_stats = runpy.run_path(str(Path(__file__).resolve().parents[3] /
                                   '2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py'))['paired_stats']
source = Path(sys.argv[1])
data = json.loads(source.read_text())
arms = defaultdict(dict)
for row in data['rows']:
    arm, index = row['arm'], row['round']
    assert row['success'] and row['returncode'] == 0, row
    assert row['output'] == data['expected']['wasm'], row
    assert row['warnings'] == data['expected']['warnings'], row
    first = arm in ('install', 'install-compile', 'install-predict')
    later = arm in ('install', 'install-later-pair', 'install-predict')
    assert row['compile_installed'] == first, row
    assert row['checkpoints'] == ([[0, 1028193, 1], [1, 1037136, 1]] if later else []), row
    assert index not in arms[arm], row
    value = {name.removesuffix('_ns')+'_ms': row[name]/1e6
             for name in ('wall_ns', 'pure_check_ns', 'lifetime_ns') if name in row}
    value['pressure_ms'] = row['cpu_pressure_us']/1000
    labels = (['compile'] if first else []) + (['open', 'complete'] if later else [])
    assert len(row['packets']) == len(labels), row
    for name, packet in zip(labels, row['packets']):
        value[f'ready_{name}_ms'] = packet[-1]/1e6
    arms[arm][index] = value

with gzip.open(source.with_suffix('.log.gz'), 'rt') as stream:
    value = None
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'RUN':
            value = arms[fields[1]][int(fields[4])]
        if value is not None and fields[0] == 'LIVE_CHECKPOINT_SPAN':
            if fields[1] == 'prefix' and 'prefix_ms' in value:
                value['compile_launch_prefix_ms'] = value['prefix_ms']
            if fields[1] == 'join' and 'join_ms' in value:
                value['compile_join_ms'] = value['join_ms']
            value[fields[1].replace('-', '_')+'_ms'] = int(fields[2])/1e6
        if value is not None and fields[0] == 'LIVE_PAYLOAD_ROOT_RECEIVE':
            value['payload_wait_ms'] = int(fields[2])/1e6
        if value is not None and fields[0] == 'LIVE_ROOT_INPUT_RECEIVE':
            value['roots_wait_ms'] = int(fields[1])/1e6

results = {}
for arm, rounds in arms.items():
    for value in rounds.values():
        if 'prefix_ms' in value:
            value['through_complete_ms'] = value['prefix_ms'] + value['join_ms']
    fields = set.intersection(*(set(value) for value in rounds.values()))
    item = results[arm] = dict(rounds=len(rounds), medians={
        field: round(median(row[field] for row in rounds.values()), 3) for field in sorted(fields)
    })
    for name, reference in arms.items():
        if name == arm:
            continue
        assert rounds.keys() == reference.keys()
        common = fields & set.intersection(*(set(value) for value in reference.values()))
        item['vs_'+name] = {
            field: paired_stats([row[field] - reference[index][field] for index,row in rounds.items()])
            for field in sorted(common) if field.endswith('_ms')
        }
print(json.dumps(results, indent=2))
