#!/usr/bin/env python3
"""Compare inherited snapshot variants and separate coordinator prefix cost."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy
from statistics import median


LOWER = Path(__file__).resolve().parents[1] / 'lower-body-batch'
BASE = runpy.run_path(str(LOWER / 'summarize.py'))


def summarize(path):
    report = json.loads(path.read_bytes())
    groups = defaultdict(dict)
    for row in report['rows']:
        prefix = row.get('snapshot', {}).get('prefix', {})
        groups[row['mode']][row['round']] = {
            'ms': row['ms'], 'minor_faults': row['minor_faults'], 'system_ms': row['system_ms'],
            **{'prefix_' + k: v for k, v in prefix.items()},
            **({'check_ms': row['check_ms']} if 'check_ms' in row else {}),
        }
    comparisons = dict(
        ordinary=('effects:compile-idle', 'effects:compile-idle-omit',
                  'install:alternate', 'install:fast', 'install:fast-wait'),
        **{'effects:compile-idle': ('effects:compile-idle-omit',),
           'install:alternate': ('install:fast', 'install:fast-wait')},
    )
    paired = {}
    for baseline, candidates in comparisons.items():
        for candidate in candidates:
            if baseline not in groups or candidate not in groups:
                continue
            a, b = groups[baseline], groups[candidate]
            assert a.keys() == b.keys()
            paired[f'{candidate} vs {baseline}'] = {
                k: BASE['PAIRED_STATS']([row[k] - a[r][k] for r, row in b.items()])
                for k in next(iter(b.values()))
            }
    medians = {arm: {k: median(row[k] for row in rows.values()) for k in next(iter(rows.values()))}
               for arm, rows in groups.items()}
    return dict(loads=report['loads'], medians=medians, paired=paired, compiler=BASE['load'](path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('report', nargs='+', type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps({path.stem: summarize(path) for path in args.report}, indent=2) + '\n')


if __name__ == '__main__':
    main()
