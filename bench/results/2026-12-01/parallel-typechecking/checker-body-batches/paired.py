#!/usr/bin/env python3
"""Summarize matched cold and checker-window timings for live batch installs."""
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
                 pure_ms=(phases['typecheck_ns']-phases['lifetime_ns'])/1e6)
    stamps = {name: list(map(int, values)) for name, *values in row['marks']}
    if 'launch' in stamps and 'reaped' in stamps:
        start, end = stamps['launch'], stamps['reaped']
        entry.update(window_ms=(end[0]-start[0])/1e6,
                     coordinator_user_ms=(end[1]-start[1])/1e3,
                     coordinator_system_ms=(end[2]-start[2])/1e3)
    arms[row['cut']][row['round']] = entry
summary = {}
for arm, rounds in arms.items():
    medians = {field: round(median(entry[field] for entry in rounds.values()), 3)
               for field in next(iter(rounds.values()))}
    group = [row for row in report['rows'] if row['cut'] == arm]
    counts = Counter(item[2] for row in group for item in row['transfer'] if item[0] == 'installed')
    summary[arm] = dict(medians_ms=medians, installs=dict(counts), rows=len(rounds))
candidate_name = f'q{report["target"]}'
candidate = arms[candidate_name]
for arm, reference in arms.items():
    if arm == candidate_name:
        continue
    assert set(reference) == set(candidate)
    fields = reference[0].keys() & candidate[0].keys()
    summary[candidate_name][f'vs_{arm}'] = {field: paired([row[field]-reference[i][field] for i,row in candidate.items()])
                                             for field in sorted(fields)}
print(json.dumps(summary, indent=2))
