#!/usr/bin/env python3
"""Compare packet timing and verify the installed checkpoints and fallback."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median
import sys


report, helper = map(Path, sys.argv[1:])
paired_stats = runpy.run_path(str(helper))['paired_stats']
data = json.loads(report.read_bytes())
records = defaultdict(dict)
for row in data['rows']:
    assert row['returncode'] == 0, row
    assert row['output'] == data['expected']['wasm'] and row['warnings'] == data['expected']['warnings'], row
    arm = row['arm']
    assert row['round'] not in records[arm]
    record = records[arm][row['round']] = {'wall_ms': row['wall_ns'] / 1e6}
    if arm == 'ordinary':
        assert row['success'] and not row['compile_installed'] and not row['checkpoints']
        continue
    assert row['compile_installed'], row
    assert row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1]], row
    assert not row['success'] and len(row['packets']) == 4, row
    packet = row['packets'][-1]
    record.update(prepare_bytes=packet[0], prepare_work_ms=packet[6] / 1e6,
                  prepare_pack_ms=packet[7] / 1e6, prepare_ready_ms=packet[8] / 1e6)

with gzip.open(report.with_suffix('.log.gz'), 'rt') as stream:
    current = None
    for line in stream:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == 'RUN':
            arm, index = fields[1], int(fields[4])
            current = records[arm][index]
            current['reused'] = []
        elif fields[0] == 'LIVE_CALLEE_REUSE':
            assert current is not None
            current['reused'].append(int(fields[1]))
        elif fields[0] == 'LIVE_PREP_SPEC_COUNT':
            assert current is not None
            current['specs'] = list(map(int, fields[1:]))
        elif fields[0] == 'LIVE_PREP_SPEC_REJECT':
            assert current is not None
            current['spec_rejected'] = True

out = {}
for arm, rounds in records.items():
    measurements = list(rounds.values())
    stats = out[arm] = {'rounds': len(rounds)}
    if arm != 'ordinary':
        assert all(m.get('spec_rejected') and m.get('specs') == [3013, 3355] for m in measurements), arm
        counts = defaultdict(int)
        for measurement in measurements:
            for node in measurement['reused']:
                counts[node] += 1
        stats['reuse_counts'] = dict(sorted(counts.items()))
    keys = [key for key, value in measurements[0].items() if type(value) in (float, int)]
    stats['medians'] = {key: round(median(m[key] for m in measurements), 3) for key in keys}
    for ref in ('ordinary', 'install', 'install-receipt-both'):
        if ref not in records or ref == arm:
            continue
        other = records[ref]
        assert rounds.keys() == other.keys()
        stats['vs_' + ref] = {key: paired_stats([should[key] - other[i][key] for i, should in rounds.items()])
                              for key in keys if key.endswith('_ms') and key in next(iter(other.values()))}
print(json.dumps(out, indent=2))
