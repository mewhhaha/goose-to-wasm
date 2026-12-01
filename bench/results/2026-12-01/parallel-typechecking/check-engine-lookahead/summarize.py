#!/usr/bin/env python3
"""Summarize warmup and checking windows from matched Blot2 rounds."""
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired_stats = runpy.run_path(str(Path(__file__).parents[1] /
                                  'prepare-at-demand' / 'summarize.py'))['paired_stats']


def describe(path):
    report = json.loads(path.read_text())
    arms = {}
    for row in report['rows']:
        assert row['match']
        arms.setdefault(row['cut'], {})[row['round']] = row
    ordinary = arms['ordinary']
    result = {}
    for cut, series in arms.items():
        sample = list(series.values())
        stats = dict(
            wall_ms=round(median(r['wall_ns'] for r in sample) / 1e6, 3),
            vs_ordinary=paired_stats([(row['wall_ns'] - ordinary[index]['wall_ns']) / 1e6
                                      for index, row in series.items()]))
        if cut != 'ordinary':
            for row in sample:
                assert row['worker'] == [[0, 0]]
            for key, values in {
                'launch_ms': [(r['window'][0][1] - r['window'][0][0]) / 1e6 for r in sample],
                'demand_ms': [(r['window'][0][2] - r['window'][0][0]) / 1e6 for r in sample],
                'worker_ms': [(r['tapes'][1][2] - r['tapes'][1][1]) / 1e6 for r in sample],
                'worker_user_ms': [r['tapes'][1][4] / 1e3 for r in sample],
                'worker_system_ms': [r['tapes'][1][5] / 1e3 for r in sample],
                'after_demand_ms': [(r['tapes'][1][2] - r['window'][0][2]) / 1e6 for r in sample],
                'ordered_body_ms': [(r['window'][0][3] - r['window'][0][2]) / 1e6 for r in sample],
                'worker_diagnostics': [r['tapes'][1][6] for r in sample],
                'worker_frames': [r['tapes'][1][8] for r in sample],
                'ordered_frames': [r['tapes'][0][8] for r in sample],
            }.items():
                stats[key] = round(median(values), 3)
        result[cut] = stats
    return result


files = [Path(name) for name in sys.argv[1:]]
print(json.dumps({path.stem: describe(path) for path in files}, indent=2))
