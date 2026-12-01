#!/usr/bin/env python3
"""Replay measured readiness and costs when the three checkpoints overlap."""
import gzip
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys


traces, early_report, pair_report = map(Path, sys.argv[1:])
early = json.loads(early_report.read_text())['project-prime-views-fast-sparse-checkout']
pair = json.loads(pair_report.read_text())['install-pair-touch']
early_cost = early['vs_ordinary']
pair_cost = pair['vs_ordinary']
early_run = early['medians']
pair_run = pair['medians']

calls = dict(early_launch=(9603, 323611), pair_launch=(9721, 546908),
             compile=(9854, 660668), init_open=(1038202, 1028193), complete=(1038347, 1037136),
             validate_bodies=(635492, 189882))
target = {target: name for name, (_, target) in calls.items()}
call_name = {value: key for key, value in calls.items()}
cases = []
for path in sorted(traces.glob('trace-*.tsv.gz')):
    timing = {}
    seen = set()
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            stamp, tag, node, _, call, _ = map(int, line.split())
            if tag in (101, 102) and (call, node) in call_name:
                timing.setdefault(call_name[call, node], [stamp])
            if tag == 2 and node in target and target[node] in ('compile', 'init_open', 'complete'):
                name = target[node]
                assert name in timing and name not in seen
                timing[name].append(stamp)
                seen.add(name)
    assert seen == {'compile', 'init_open', 'complete'}
    start = timing['early_launch'][0]
    cases.append((path.name, {key: [(n-start)/1e6 for n in values] for key, values in timing.items()}))

early_prefix = early_cost['prefix_wall_ms']['median_ms']
pair_prefix = pair_run['first_prefix_ms'] - json.loads(pair_report.read_text())['ordinary']['medians']['part_to_open_ms']
later_gap = pair_cost['part_between_ms']['median_ms']
readiness = {'compile': early_run['prefix_wall_ms'] + early_run['ready_relative_ms'],
             'init_open': pair_run['first_ready_since_launch_ms'],
             'complete': pair_run['second_ready_since_launch_ms']}
merge = {'compile': early_run['join_wall_ms'], 'init_open': pair_run['first_join_ms'], 'complete': pair_run['join_ms']}


def simulate(times, use_early, use_pair, pair_lead):
    shift = 0
    ready = {}
    waits = {}
    for key in ('early_launch', 'pair_launch', 'compile', 'init_open', 'complete'):
        at = times[key][0] + shift
        if key == 'early_launch' and use_early:
            ready['compile'] = at + readiness['compile']
            shift += early_prefix
        elif key == 'pair_launch' and use_pair:
            for task in ('init_open', 'complete'):
                ready[task] = at + readiness[task] - pair_lead
            shift += pair_prefix
        elif key in ready:
            waits[key] = max(0, ready[key]-at)
            shift += waits[key] + merge[key] - (times[key][1]-times[key][0])
            if key == 'init_open':
                shift += later_gap
    return dict(wait_ms={key: round(value, 3) for key,value in waits.items()}, delta_ms=round(shift, 3))


result = dict(inputs=dict(readiness_ms=readiness, merge_ms=merge, early_prefix_ms=early_prefix,
                          pair_prefix_ms=pair_prefix, pair_between_ms=later_gap), models={})
for use_early, use_pair in product((False, True), repeat=2):
    if not (use_early or use_pair):
        continue
    for extra_lead in (0, 10, 20) if use_early and use_pair else (0,):
        arm = f'early_{int(use_early)}_pair_{int(use_pair)}_lead_{extra_lead}'
        rows = [dict(trace=trace, **simulate(times,use_early,use_pair,extra_lead)) for trace,times in cases]
        result['models'][arm] = dict(rows=rows, median_ms=median(row['delta_ms'] for row in rows))
candidate_rows = []
for trace, times in cases:
    lead = times['pair_launch'][0] - times['validate_bodies'][0]
    assert 0 < lead < 30
    candidate_rows.append(dict(trace=trace, lead_ms=round(lead, 3),
                               **simulate(times, True, True, lead)))
result['validate_bodies_cut'] = dict(call=calls['validate_bodies'][0], rows=candidate_rows,
                                    median_ms=median(row['delta_ms'] for row in candidate_rows))
print(json.dumps(result, indent=2))
