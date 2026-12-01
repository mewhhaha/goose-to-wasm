#!/usr/bin/env python3
"""Summarize live adoption, output equality, and paired cold compilation."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired = runpy.run_path(str(Path(__file__).parents[1] / 'prepare-at-demand' / 'summarize.py'))['paired_stats']


def values(values):
    return dict(count=len(values), median_ms=round(median(values), 3),
                range_ms=[round(min(values), 3), round(max(values), 3)])


def report(path):
    data = json.loads(path.read_text())
    arms = defaultdict(dict)
    results = {}
    for row in data['rows']:
        arms[row['cut']][row['round']] = row
    for cut, arm in arms.items():
        rows = list(arm.values())
        arm_summary = results[cut] = dict(rows=len(rows), output_matches=sum(r['match'] for r in rows),
                                          wall=values([r['wall_ns']/1e6 for r in rows]))
        events = defaultdict(lambda: defaultdict(list))
        for row in rows:
            for tag, side, body, ns in row['transfer']:
                events[tag][side + ':' + body].append(int(ns)/1e6)
        arm_summary['events'] = {tag: {body: values(times) for body, times in bodies.items()}
                                 for tag, bodies in events.items()}
        hashes = Counter(r.get('specs') for r in rows if r.get('specs'))
        if hashes:
            arm_summary['specialization_hashes'] = dict(hashes)
        if all(r.get('phases') for r in rows):
            arm_summary['pure_checking'] = values([
                (r['phases']['typecheck_ns']-r['phases']['lifetime_ns'])/1e6 for r in rows])
        if cut != 'ordinary':
            arm_summary['worker_success'] = sum(r['worker']==[[0,0]] and r['tapes'][1][6:8]==[0,0]
                                               for r in rows)
            arm_summary['worker_ms'] = values([(r['tapes'][1][2]-r['tapes'][1][1])/1e6
                                               for r in rows])
            arm_summary['reap_lower_bound_ms'] = values([max(0, r['tapes'][1][2]-r['window'][0][3])/1e6
                                                        for r in rows])
            if 'ordinary' in arms:
                arm_summary['vs_ordinary'] = paired([
                    (r['wall_ns']-arms['ordinary'][key]['wall_ns'])/1e6 for key, r in arm.items()])
                if 'pure_checking' in arm_summary:
                    arm_summary['pure_checking_vs_ordinary'] = paired([
                        ((r['phases']['typecheck_ns']-r['phases']['lifetime_ns']) -
                         (arms['ordinary'][k]['phases']['typecheck_ns']-arms['ordinary'][k]['phases']['lifetime_ns']))/1e6
                        for k, r in arm.items()])
            if cut.startswith(('i', 'q')) and '177' in arms:
                shadow = arms['177']
                arm_summary['vs_shadow'] = paired([(r['wall_ns']-shadow[key]['wall_ns'])/1e6
                                                   for key, r in arm.items()])
                if 'pure_checking' in arm_summary:
                    arm_summary['pure_checking_vs_shadow'] = paired([
                        ((r['phases']['typecheck_ns']-r['phases']['lifetime_ns']) -
                         (shadow[k]['phases']['typecheck_ns']-shadow[k]['phases']['lifetime_ns']))/1e6
                        for k, r in arm.items()])
    return results


print(json.dumps({path.stem: report(path) for path in map(Path, sys.argv[1:])}, indent=2))
