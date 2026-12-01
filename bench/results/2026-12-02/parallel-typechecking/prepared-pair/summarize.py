#!/usr/bin/env python3
"""Pair timing runs by round and verify that the requested work ran."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired_stats = runpy.run_path(str(Path(__file__).parents[3] /
                                   '2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py'))['paired_stats']
source = Path(sys.argv[1])
data = {}
for row in json.loads(source.read_text())['rows']:
    assert row['success'], row
    if row['round'] < 0:
        continue
    arm, index = row['arm'], row['round']
    value = data[arm, index] = {
        key.removesuffix('_ns')+'_ms': row[key]/1e6
        for key in ('wall_ns', 'pure_check_ns', 'lifetime_ns', 'parse_ns', 'backend_ns') if key in row
    }
    value['pressure_ms'] = row['cpu_pressure_us']/1000
    for name, packet in zip(('first', 'second'), row['packets']):
        value[f'ready_{name}_ms'] = packet[-1]/1e6
        value[f'pack_{name}_ms'] = packet[-2]/1e6

with gzip.open(source.with_suffix('.log.gz'), 'rt') as stream:
    value = None
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        tag = fields[0]
        if tag == 'RUN':
            value = data.get((fields[1], int(fields[4])))
        elif value is not None:
            if tag == 'LIVE_CHECKPOINT_SPAN':
                value[fields[1].replace('-', '_')+'_ms'] = int(fields[2])/1e6
            elif tag == 'LIVE_PREFIX_PART':
                value['part_'+fields[1]+'_ms'] = int(fields[2])/1e6
            elif tag == 'LIVE_INHERIT_HOLES':
                value['stage_ms'] = int(fields[-1])/1e6
            elif tag == 'LIVE_HYBRID_COPIED':
                value['copy_pages'] = int(fields[1])
            elif tag == 'LIVE_MIRROR_COPY':
                value['copy_ms'] = int(fields[-1])/1e6
            elif tag == 'LIVE_PAIR_PREPARED':
                assert fields[1] == '1', line
                value['prep_ms'] = int(fields[-1])/1e6
                value['prep_pages'] = int(fields[3])
            elif tag == 'LIVE_PAIR_IMAGE_USED':
                assert fields[1] == '1', line
                value['prep_wait_ms'] = int(fields[-1])/1e6
            elif tag == 'LIVE_PAIR_PACKET_WARM':
                stage = int(fields[1])
                value[f'warm{stage}_ms'] = int(fields[-1])/1e6
                value[f'warm{stage}_pages'] = int(fields[2])+int(fields[3])
            elif tag == 'LIVE_PAIR_PACKET_JOIN':
                stage = int(fields[1])
                value[f'warm_join{stage}_ms'] = int(fields[-1])/1e6

by_arm = defaultdict(dict)
for (arm, index), value in data.items():
    if 'join_ms' in value:
        value['through_second_ms'] = value['prefix_ms']+value['join_ms']
    if 'first_prefix_ms' in value:
        value['first_ready_since_launch_ms'] = value['first_prefix_ms']+value['ready_first_ms']
        value['second_ready_since_launch_ms'] = value['prefix_ms']+value['ready_second_ms']
    by_arm[arm][index] = value

results = {}
for arm, rounds in by_arm.items():
    fields = set.intersection(*(set(value) for value in rounds.values()))
    item = results[arm] = dict(rounds=len(rounds), medians={
        field: round(median(row[field] for row in rounds.values()), 3) for field in sorted(fields)
    })
    for name, reference in by_arm.items():
        if name == arm:
            continue
        assert rounds.keys() == reference.keys()
        common = fields & set.intersection(*(set(value) for value in reference.values()))
        item['vs_'+name] = {
            field: paired_stats([row[field] - reference[index][field] for index,row in rounds.items()])
            for field in sorted(common) if field.endswith('_ms')
        }
print(json.dumps(results, indent=2))
