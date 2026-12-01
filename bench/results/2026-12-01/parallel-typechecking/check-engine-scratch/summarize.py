#!/usr/bin/env python3
"""Compare integer-list producers and a guarded rewind on frozen Blot2."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys


report = {}
for path in map(Path, sys.argv[1:]):
    messages = json.loads(path.read_text())
    active = defaultdict(lambda: [Counter(), Counter()])
    rewinds = []
    with gzip.open(path.with_suffix('.log.gz'), 'rt') as log:
        for line in log:
            if line.startswith('LIVE_ENGINE_LANE_SCRATCH '):
                side, body, _, owner, site, kind = map(int, line.split()[1:])
                active[body][side][owner, site, kind] += 1
            elif line.startswith('LIVE_ENGINE_LANE_TRIM '):
                side, body, count, prefix_same, live = map(int, line.split()[1:])
                rewinds.append(dict(side=side, body=body, rows=count,
                                    unchanged_prefix=bool(prefix_same), live_root=bool(live)))
    counts = {}
    for fn, (ordered, worker) in active.items():
        def differences(a, b):
            return [dict(generated_function=owner, generated_line=site,
                         append_function=kind, count=count)
                    for (owner, site, kind), count in sorted((a-b).items())]

        counts[fn] = dict(ordered=ordered.total(), worker=worker.total(),
                          ordered_only=differences(ordered, worker),
                          worker_only=differences(worker, ordered))
    report[path.stem] = dict(output_match=all(r['match'] for r in messages['rows']),
                             workers=[dict(exit=r['worker'], diagnostics=r['tapes'][1][6:8])
                                      for r in messages['rows'] if r['cut'] != 'ordinary'],
                             appends=counts, rewinds=rewinds)
print(json.dumps(report, indent=2))
