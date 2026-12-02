#!/usr/bin/env python3
"""Verify the cold comparison and report paired wall times."""
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired_stats = runpy.run_path(str(Path(__file__).parents[3] /
                                   '2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py'))['paired_stats']

data = json.loads(Path(sys.argv[1]).read_text())
checkpoints = {
    'ordinary': [],
    'install': [[0, 1028193, 1]],
    'install@9721': [[0, 1028193, 1], [1, 1037136, 1]],
}
times = defaultdict(dict)
for row in data['rows']:
    arm = row['arm']
    assert row['success'] and row['returncode'] == 0, row
    assert row['checkpoints'] == checkpoints[arm], row
    assert row['output'] == data['expected']['wasm'], row
    assert row['warnings'] == data['expected']['warnings'], row
    assert row['round'] not in times[arm], row
    times[arm][row['round']] = row['wall_ns'] / 1e6

assert times.keys() == checkpoints.keys()
ordinary = times['ordinary']
later = times['install@9721']
results = {}
for arm, rounds in times.items():
    assert rounds.keys() == ordinary.keys()
    result = results[arm] = {'rounds': len(rounds), 'median_ms': round(median(rounds.values()), 3)}
    if arm != 'ordinary':
        result['versus_ordinary'] = paired_stats([wall - ordinary[i] for i, wall in rounds.items()])
    if arm == 'install':
        result['versus_later'] = paired_stats([wall - later[i] for i, wall in rounds.items()])
print(json.dumps(results, indent=2))
