#!/usr/bin/env python3
"""Derive independent launch windows from the measured ordered call sites."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import statistics

p = argparse.ArgumentParser(description=__doc__)
for name in ('profile', 'adaptive', 'output'):
    p.add_argument(name, type=Path)
args = p.parse_args()
data = json.loads(args.profile.read_text())
plans = json.loads(args.adaptive.read_text())['candidates']
outer = '10092:10311:1038700'
minimum = 15_000_000
signals = {}
for window in data['summary']:
    rows = [row for row in data['rows'] if row['window'] == window and row['mode'] == 'stream'
            and row['kind'] == 'wasm']
    by_target = defaultdict(list)
    for row in rows:
        for group in row['ordered']['groups']['online']['100000']['largest']:
            if group['site'] < 0 or group['function'] == int(window.split(':')[2]):
                continue
            by_target[(group['site'], group['function'])].append(group['end']-group['start'])
    if not window.endswith(':1038700'):
        continue
    signals[window] = {
        key: statistics.median(costs)
        for key, costs in by_target.items()
        if len(costs) == len(rows) and statistics.median(costs) >= minimum
    }
# Require consistency at the earliest launch to select sizable work.
selection = [(site, target) for site, target in sorted(signals[outer])]
results = {
    f'{window.split(":")[0]}:{site}:{target}': plans[outer]
    for window in signals
    for site, target in selection
}
args.output.write_text(json.dumps(dict(candidates=results,
                                       candidates_ms={
                                           window: {f'{site}:{target}': ns/1e6 for (site, target), ns in rows.items()}
                                           for window, rows in signals.items()
                                       }), indent=2)+'\n')
