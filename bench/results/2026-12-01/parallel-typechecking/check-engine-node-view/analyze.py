#!/usr/bin/env python3
"""Compare costs of holding an image, checking bodies, and installing results."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired = runpy.run_path(str(Path(__file__).parents[1] / 'prepare-at-demand' / 'summarize.py'))['paired_stats']


def stats(values):
    return dict(median=round(median(values), 3), minimum=round(min(values), 3),
                maximum=round(max(values), 3))


def row_metrics(row):
    out = dict(cold_ms=row['wall_ns']/1e6, pressure_ms=row['cpu_pressure_us']/1e3)
    if row['phases']:
        out['pure_ms'] = (row['phases']['typecheck_ns']-row['phases']['lifetime_ns'])/1e6
    tape = row['tapes'][1] if len(row['tapes']) == 2 else None
    if tape and tape[2]:
        out['worker_ms'] = (tape[2]-tape[1])/1e6
        if row['window']:
            launch, _, demand, _ = row['window'][0]
            out['worker_setup_ms'] = (tape[1]-launch)/1e6
            out['worker_after_demand_ms'] = (tape[2]-demand)/1e6
        out['worker_user_ms'] = tape[4]/1e3
        out['worker_system_ms'] = tape[5]/1e3
    marks = {name: list(map(int, values)) for name, *values in row['marks']}
    for key, start, end in (('setup', 'launch', 'launched'), ('prefix', 'launch', 'prelude'),
                            ('annotation', 'prelude', 'prelude-return'), ('demand', 'launch', 'demand'),
                            ('window', 'launch', 'returned'), ('materialized', 'launch', 'reaped'),
                            ('reap', 'returned', 'reaped')):
        if start not in marks or end not in marks:
            continue
        for i, (metric, denominator) in enumerate((('wall_ms', 1e6), ('user_ms', 1e3),
                                                   ('system_ms', 1e3), ('minor_faults', 1),
                                                   ('voluntary_switches', 1), ('involuntary_switches', 1))):
            out[f'{key}_{metric}'] = (marks[end][i]-marks[start][i])/denominator
    return out


def report(path):
    result = {}
    arms = defaultdict(dict)
    group = defaultdict(list)
    for row in json.loads(path.read_text())['rows']:
        arms[row['cut']][row['round']] = row_metrics(row)
        group[row['cut']].append(row)
    for mode, rows in group.items():
        out = result[mode] = dict(matches=sum(r['match'] for r in rows), rows=len(rows))
        events = defaultdict(lambda: defaultdict(list))
        for row in rows:
            for tag, side, item, value in row['transfer']:
                if tag == 'head-template':
                    events[f'{tag}_mib'][side].append(int(item)/1024**2)
                    events[f'{tag}_extents'][side].append(int(value))
                else:
                    events[tag][item].append(int(value)/1e6)
        out['events'] = {tag: {item: dict(count=len(values), **stats(values))
                              for item, values in groups.items()} for tag, groups in events.items()}
        mapped = defaultdict(list)
        for row in rows:
            for side, action, pages, ranges, ns in row['node_maps']:
                mapped[f'{side}:{action}'].append((pages, ranges, ns/1e6))
        out['node_maps'] = {key: dict(count=len(values), pages=stats([x[0] for x in values]),
                                     ranges=stats([x[1] for x in values]),
                                     time_ms=stats([x[2] for x in values]))
                            for key, values in mapped.items()}
        out['node_misses'] = [page for row in rows for page in row['node_misses']]
        views = [record for row in rows for record in row['checked_view']]
        if views:
            out['checked_view'] = dict(count=len(views),
                                       pages=stats([v[0] for v in views]),
                                       spans=stats([v[1] for v in views]),
                                       commit_ms=stats([v[2]/1e6 for v in views]))
        hashes = Counter(row['specs'] for row in rows if row['specs'])
        if hashes:
            out['specializations'] = dict(hashes)
        metrics = arms[mode]
        keys = set.intersection(*(set(fields) for fields in metrics.values()))
        out['metrics'] = {k: stats([row[k] for row in metrics.values()]) for k in sorted(keys)}
        for prev in ('ordinary','o177','e177','a177','x177'):
            if mode != prev and prev in arms and set(metrics) == set(arms[prev]):
                reference = arms[prev]
                base_keys = set.intersection(*(set(fields) for fields in reference.values()))
                out[f'vs_{prev}'] = {k: paired([row[k]-reference[i][k] for i,row in metrics.items()])
                                     for k in sorted(keys & base_keys) if k.endswith('_ms')}
    return result


print(json.dumps({path.stem: report(path) for path in map(Path, sys.argv[1:])}, indent=2))
