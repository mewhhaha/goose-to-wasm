#!/usr/bin/env python3
"""Measure projected reuse strictly inside the ordered annotation call."""
import json
from pathlib import Path
import sys


readiness, trace = map(Path, sys.argv[1:])
module = {}
exec(readiness.read_text().split('\nresults = []', 1)[0], module)
output = []
for run in module['read_trace'](trace):
    ordered_preludes = [x for x in run['bodies'][0] if x[2] == 265628 and x[5] > x[4]]
    if not ordered_preludes:
        continue
    _, _, _, _, begin, end, _, _ = max(ordered_preludes, key=lambda x:x[5]-x[4])
    run['window'][2] = begin
    run['bodies'][0] = [row for row in run['bodies'][0] if row[4] >= begin and row[5] <= end]
    output.append(dict(round=run['round'], ordinary_ms=(end-begin)/1e6, **module['analyze'](run)))
print(json.dumps(output,indent=2))
