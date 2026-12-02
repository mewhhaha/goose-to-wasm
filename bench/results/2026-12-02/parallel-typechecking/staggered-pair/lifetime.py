#!/usr/bin/env python3
"""Summarize lifetime work independently from worker CPU and promotion cost."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


PAIRED = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'lower-body-batch' / 'summarize.py'))['PAIRED_STATS']


def summarize(path):
    report = json.loads(path.read_bytes())
    groups = defaultdict(dict)
    for row in report['rows']:
        total, = row['postcheck']['total']
        promote = sum(sample['ms'] for sample in row['postcheck'].get('promote', ()))
        groups[row['mode']][row['round']] = {
            'life_wall_ms': total['ms'], 'life_user_ms': total['user_ms'],
            'life_system_ms': total['system_ms'], 'life_faults': total['minor_faults'],
            'promote_ms': promote, 'life_with_promote_ms': total['ms'] + promote,
            'wall_ms': row['ms'],
        }
    medians = {arm: {k: median(row[k] for row in rows.values()) for k in next(iter(rows.values()))}
               for arm, rows in groups.items()}
    paired = {}
    for baseline, candidate in (('ordinary', 'install:fast-wait'),
                                ('ordinary', 'install:alternate'),
                                ('install:fast-wait', 'install:alternate')):
        a, b = groups[baseline], groups[candidate]
        assert a.keys() == b.keys()
        paired[f'{candidate} vs {baseline}'] = {
            metric: PAIRED([row[metric] - a[index][metric] for index, row in b.items()])
            for metric in next(iter(b.values()))
        }
    return dict(loads=report['loads'], medians=medians, paired=paired)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps(summarize(args.report), indent=2) + '\n')


if __name__ == '__main__':
    main()
