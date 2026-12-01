"""Summarize paired cold and checker-phase measurements from the streamed harness."""
import argparse
from collections import defaultdict
import gzip
import json
import runpy
from pathlib import Path
from statistics import median

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--estimator', type=Path, required=True)
args = parser.parse_args()
estimate = runpy.run_path(str(args.estimator))['estimate']

runs = {}
for row in json.loads(args.report.read_text())['rows']:
    if row['round'] < 0:
        continue
    assert row['success'], row
    key = row['arm'], row['round']
    assert key not in runs
    data = runs[key] = {field.removesuffix('_ns') + '_ms': row[field] / 1e6 for field in
                        ('wall_ns', 'pure_check_ns', 'lifetime_ns', 'backend_ns') if field in row}
    for name, packet in zip(('open', 'complete'), row['packets']):
        data[f'packet.{name}.ready_ms'] = packet[-1] / 1e6
        data[f'packet.{name}.encode_ms'] = packet[-2] / 1e6

with gzip.open(args.report.with_suffix('.log.gz'), 'rt') as trace:
    current = None
    for line in trace:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == 'RUN':
            _, arm, jobs, kind, i = parts
            current = runs.get((arm, int(i)))
        if current is None:
            continue
        if parts[0] in ('LIVE_CHECKPOINT_SPAN', 'LIVE_PREFIX_PART'):
            role = 'span' if parts[0].endswith('SPAN') else 'prefix'
            _, name, wall, user, system, faults = parts
            for label, value in (('wall_ms', int(wall) / 1e6), ('user_ms', int(user) / 1e6),
                                 ('system_ms', int(system) / 1e6), ('faults', int(faults))):
                current[f'{role}.{name}.{label}'] = value
        if parts[0] == 'LIVE_MERGE_PART':
            _, stage, phase, table, elapsed = parts
            name = f'merge.{stage}.{phase}'
            current[name] = current.get(name, 0) + int(elapsed) / 1e6
        if parts[0] == 'LIVE_NODE_PROJECT':
            stage = 1 if 'nodes.0.mapping' in current else 0
            for label, elapsed in zip(('mapping', 'storage', 'prefix', 'appends'), parts[-4:]):
                current[f'nodes.{stage}.{label}'] = int(elapsed) / 1e6
        if parts[0] == 'LIVE_INHERIT_HOLES':
            current['snapshot.setup_ms'] = int(parts[-1]) / 1e6
            current['snapshot.windows'] = int(parts[1])
        if parts[0] == 'LIVE_HYBRID_COPIED':
            current['snapshot.copied_pages'] = int(parts[1])

by_arm = defaultdict(dict)
for (arm, index), data in runs.items():
    if 'span.prefix.wall_ms' in data:
        data['through_return_ms'] = data['span.prefix.wall_ms'] + data['span.join.wall_ms']
        wait = max(0, data.get('packet.complete.ready_ms', 0))
        data['through_return_without_packet_wait_ms'] = data['through_return_ms'] - wait
    by_arm[arm][index] = data

medians = {}
paired = {}
for arm, rounds in by_arm.items():
    fields = set.intersection(*(set(data) for data in rounds.values()))
    medians[arm] = {field: median(row[field] for row in rounds.values()) for field in sorted(fields)}
    paired[arm] = {}
    for baseline in ('ordinary', 'install'):
        if arm == baseline or baseline not in by_arm:
            continue
        reference = by_arm[baseline]
        assert reference.keys() == rounds.keys()
        common = fields & set.intersection(*(set(data) for data in reference.values()))
        paired[arm][baseline] = {
            field: estimate([(row[field] - reference[i][field]) * 1e6 for i, row in rounds.items()])
            for field in sorted(common) if field.endswith('_ms') or field.startswith(('nodes.', 'merge.'))
        }
args.output.write_text(json.dumps({'medians': medians, 'paired': paired}, indent=2) + '\n')
