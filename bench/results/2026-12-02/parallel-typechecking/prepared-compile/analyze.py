#!/usr/bin/env python3
"""Summarize paired launch and cold timing for the prepared compile worker."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired = runpy.run_path(str(Path(__file__).parents[3] / '2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py'))['paired_stats']
source = Path(sys.argv[1])
report = json.loads(source.read_text())
arms = defaultdict(dict)
state = {}
for row in report['rows']:
    assert row['success'], row
    arm, index = row['arm'], row['round']
    if index < 0:
        continue
    values = dict(cold_ms=row['wall_ns']/1e6, pressure_ms=row['cpu_pressure_us']/1e3)
    for tag in ('pure_check_ns', 'lifetime_ns'):
        if tag in row:
            values[tag.removesuffix('_ns')+'_ms'] = row[tag]/1e6
    for phase in ('prefix', 'join'):
        for field, value in row.get(phase, {}).items():
            if field.endswith('_ns'):
                values[f'{phase}_{field.removesuffix("_ns")}_ms'] = value/1e6
    if 'join_wall_ms' in values:
        values['through_join_ms'] = values['prefix_wall_ms'] + values['join_wall_ms']
    if row['packet']:
        worker, pack, ready = row['packet'][-3:]
        values.update(worker_ms=worker/1e6, pack_ms=pack/1e6, ready_relative_ms=ready/1e6)
    arms[arm][index] = values
    state[arm, index] = values

values = None
with gzip.open(source.with_suffix('.log.gz'), 'rt') as stream:
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        tag = fields[0]
        if tag == 'RUN':
            values = state.get((fields[1], int(fields[4])))
        elif values is not None and tag in ('LIVE_CHECKOUT_START', 'LIVE_CHECKOUT_PRIME_WAIT',
                                              'LIVE_CHECKOUT_COPY_NS', 'LIVE_CHECKOUT_PRIME', 'LIVE_CHECKOUT_PRIME_USED',
                                              'LIVE_CHECKOUT_PRIME_LEAD'):
            name = {'LIVE_CHECKOUT_START': 'stage_ms', 'LIVE_CHECKOUT_PRIME_WAIT': 'prime_wait_ms',
                    'LIVE_CHECKOUT_COPY_NS': 'copy_ms', 'LIVE_CHECKOUT_PRIME': 'prime_ms',
                    'LIVE_CHECKOUT_PRIME_USED': 'map_ms', 'LIVE_CHECKOUT_PRIME_LEAD': 'prime_lead_ms'}[tag]
            values[name] = int(fields[-1])/1e6
            if tag == 'LIVE_CHECKOUT_PRIME_USED':
                values['views'] = int(fields[2])

summary = {}
for name, rounds in arms.items():
    common = set.intersection(*(set(values) for values in rounds.values()))
    summary[name] = dict(rows=len(rounds), medians={k: round(median(row[k] for row in rounds.values()), 3) for k in sorted(common)})
    for ref, reference in arms.items():
        if ref == name:
            continue
        assert rounds.keys() == reference.keys()
        keys = common.intersection(*(set(values) for values in reference.values()))
        summary[name][f'vs_{ref}'] = {k: paired([row[k]-reference[i][k] for i,row in rounds.items()])
                                     for k in sorted(keys) if k.endswith('_ms')}
print(json.dumps(summary, indent=2))
