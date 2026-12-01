#!/usr/bin/env python3
"""Summarize effect publication and lookahead deadline evidence."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys


report = {}
for path in map(Path, sys.argv[1:]):
    data = json.loads(path.read_text())
    rows = [r for r in data['rows'] if r['cut'] != 'ordinary' and r['window'] and len(r['tapes']) == 2]
    result = report[path.stem] = {
        'matched': sum(r['match'] for r in data['rows']), 'runs': len(data['rows']),
        'timings': [dict(cut=r['cut'], round=r['round'],
                         lead_ms=(r['window'][0][2] - r['window'][0][0]) / 1e6,
                         worker_start_after_launch_ms=(r['tapes'][1][1] - r['window'][0][0]) / 1e6,
                         worker_duration_ms=(r['tapes'][1][2] - r['tapes'][1][1]) / 1e6,
                         worker_result_after_demand_ms=(r['tapes'][1][2] - r['window'][0][2]) / 1e6,
                         worker_diagnostics=r['tapes'][1][6:8],
                         worker_status=r['worker']) for r in rows],
    }
    counts = Counter()
    prelude = []
    with gzip.open(path.with_suffix('.log.gz'), 'rt') as log:
        for line in log:
            if line.startswith('RUN '):
                _, cut, index = line.split()
            elif line.startswith('LIVE_ENGINE_LANE_EFFECT_'):
                tag, body, callee, new, old = line.split()
                counts[(cut, tag.removeprefix('LIVE_ENGINE_LANE_EFFECT_'), body, callee, new, old)] += 1
            elif line.startswith('LIVE_ENGINE_LANE_PRELUDE '):
                _, fn, ns, specs = line.split()
                prelude.append(dict(cut=cut, round=int(index), function=int(fn),
                                    duration_ms=int(ns) / 1e6, specializations=int(specs)))
    if counts:
        result['effect_reads'] = [dict(cut=key[0], state=key[1], body=int(key[2]), callee=int(key[3]),
                                       packet_index_or_count=int(key[4]), worker_index_or_count=int(key[5]), count=count)
                                  for key, count in sorted(counts.items())]
    if prelude:
        result['prelude'] = prelude
print(json.dumps(report, indent=2))
