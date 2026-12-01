#!/usr/bin/env python3
"""Compare cold times, ready installs and thread setup within each timing round."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired = runpy.run_path(str(Path(__file__).parents[1] / 'prepare-at-demand' / 'summarize.py'))['paired_stats']
report = json.loads(Path(sys.argv[1]).read_text())
arms = defaultdict(dict)
for row in report['rows']:
    assert row['match'] and row['exit'] == 0
    phases = row['phases']
    entry = dict(cold_ms=row['wall_ns']/1e6,
                 pure_ms=(phases['typecheck_ns']-phases['lifetime_ns'])/1e6,
                 pressure_ms=row['cpu_pressure_us']/1e3)
    stamps = {name: list(map(int, values)) for name, *values in row['marks']}
    if 'launch' in stamps and 'reaped' in stamps:
        start, end = stamps['launch'], stamps['reaped']
        entry.update(window_ms=(end[0]-start[0])/1e6,
                     coordinator_user_ms=(end[1]-start[1])/1e3,
                     coordinator_system_ms=(end[2]-start[2])/1e3)
    for key, column, label in (('thread_image', 3, 'stage_ms'), ('thread_map', 1, 'map_ms'),
                               ('thread_release', 0, 'release_ms'), ('thread_async_release', 0, 'worker_release_ms'), ('thread_prime', 2, 'prime_ms'),
                               ('thread_prime_join', 0, 'prime_wait_ms')):
        if row.get(key):
            entry[label] = row[key][0][column]/1e6
    arms[row['cut']][row['round']] = entry
summary = {}
for arm, rounds in arms.items():
    common = set.intersection(*(set(entry) for entry in rounds.values()))
    medians = {field: round(median(entry[field] for entry in rounds.values()), 3)
               for field in sorted(common)}
    group = [row for row in report['rows'] if row['cut'] == arm]
    counts = Counter(item[2] for row in group for item in row['transfer'] if item[0] == 'installed')
    summary[arm] = dict(medians_ms=medians, installs=dict(counts), rows=len(rounds))
    for reference_name, reference in arms.items():
        if reference_name == arm:
            continue
        assert set(reference) == set(rounds)
        fields = common.intersection(*(set(entry) for entry in reference.values()))
        summary[arm][f'vs_{reference_name}'] = {
            field: paired([row[field]-reference[i][field] for i,row in rounds.items()])
            for field in sorted(fields)
        }
print(json.dumps(summary, indent=2))
