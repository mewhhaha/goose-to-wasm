#!/usr/bin/env python3
"""Summarize paired cold timing differences with resampling within each series."""
import argparse
import json
from pathlib import Path
from random import Random
from statistics import median


def differences(path):
    report = json.loads(path.read_bytes())
    base, candidate = {}, {}
    for row in report['rows']:
        if row['mode'] == 'ordinary':
            base[row['round']] = row
        if row['mode'] == 'install:fast-wait':
            candidate[row['round']] = row
    assert base and base.keys() == candidate.keys()
    deltas, installs = [], []
    for index, row in base.items():
        trial = candidate[index]
        assert (row['output'], row['warnings']) == (trial['output'], trial['warnings'])
        installs.append([item['item'] for item in trial['transfers'] if item['state'] == 'installed'])
        deltas.append(trial['ms'] - row['ms'])
    return deltas, installs, (report['compiler_sha256'], report['jobs'], report['flags'], report['processors'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('series', type=Path, nargs='+')
    args = parser.parse_args()
    groups, series = [], {}
    pinned = None
    for path in args.series:
        deltas, installs, pin = differences(path)
        if pinned is None:
            pinned = pin
        assert pin == pinned
        groups.append(deltas)
        series[path.name] = dict(pairs=len(deltas), median_ms=median(deltas), wins=sum(d < 0 for d in deltas),
                                 both_checks_installed=sum(pair == [546908, 660668] for pair in installs))
    combined = [delta for group in groups for delta in group]
    random = Random(6056)
    sample = sorted(median([value for group in groups for value in random.choices(group, k=len(group))])
                    for _ in range(10_000))
    report = dict(series=series, pairs=len(combined), median_ms=median(combined), wins=sum(d < 0 for d in combined),
                  interval_ms=[sample[250], sample[9750]])
    args.out.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
