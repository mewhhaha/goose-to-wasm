#!/usr/bin/env python3
"""Summarize inherited arena pages by checker table and phase."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re
import sys


source, trace = map(Path, sys.argv[1:])
names = {int(number): name for name, number in
         re.findall(r'^#define T_([PC]_\w+) (\d+)$', source.read_text(), re.M)}
runs = []
with gzip.open(trace, 'rt') as log:
    for line in log:
        if line.startswith('RUN '):
            _, mode, index = line.split()
            run = dict(mode=mode, round=int(index), tables=defaultdict(dict))
            runs.append(run)
        elif line.startswith('LIVE_ENGINE_LANE_PAGES '):
            _, event, table, count, present, exclusive = line.split()
            run['tables'][names[int(table)]][event] = dict(pages=int(count), present=int(present), exclusive=int(exclusive))
for run in runs:
    if run['tables']:
        run['became_exclusive'] = sorted([
            dict(table=table, by_demand=records['demand']['exclusive']-records['launched']['exclusive'],
                 by_return=records['returned']['exclusive']-records['launched']['exclusive'])
            for table, records in run['tables'].items()
        ], key=lambda row: -row['by_return'])
print(json.dumps(runs, indent=2))
