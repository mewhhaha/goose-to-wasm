#!/usr/bin/env python3
"""Verify keyed sibling receipts and summarize compiler timing comparisons."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def slots(report, rows):
    compiled = iter(rows)
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as raw:
        for line in raw:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == 'RUN':
                row = next(compiled)
                assert parts[1:] == [str(row[k]) for k in ('arm', 'jobs', 'kind', 'round')]
                row['routes'] = []
                row['projected'] = {}
                receiver = False
            elif parts[:4] == ['LIVE_STREAM_ACCEPT', '1', '1037136', '1']:
                receiver = True
            elif receiver and parts[:2] == ['LIVE_OVERLAP_BODY', 'second'] and int(parts[3]) == 325700:
                assert 'decoder_ns' not in row
                row['decoder_ns'] = int(parts[5]) - int(parts[4])
            elif parts[0] == 'LIVE_KEYED_SIBLING_PROJECT':
                src, dst, accepted, words = map(int, parts[1:])
                assert src not in row['projected']
                row['projected'][src] = (dst, accepted, words)
            elif parts[0] == 'LIVE_KEYED_SIBLING_SLOT':
                index, token, sender, receiver, reason, size, started, published, requested, applied = map(int, parts[1:])
                assert index == len(row['routes'])
                accepted = row['projected'].get(sender)
                if applied >= 0:
                    assert not reason and requested and published
                    assert accepted == (receiver, 1, size) and sender != receiver
                row['routes'].append(dict(token=token, sender=sender, receiver=receiver,
                                          reason=reason, size=size, started=started, published=published,
                                          requested=requested, applied=applied))
    assert next(compiled, None) is None
    return rows


def summary(rows, estimate):
    keyed = 'install-replay-scratch-keyed'
    baseline = 'install-replay-scratch'
    groups = defaultdict(dict)
    for row in rows:
        index = row['round']
        group = groups[row['arm']]
        if index < 0:
            index = f'{row["jobs"]}-{row["kind"]}'
        assert index not in group
        group[index] = row
    if groups[keyed].keys() != groups[baseline].keys() or groups[keyed].keys() != groups['ordinary'].keys():
        raise ValueError('qualify every worker count or time every arm in the same round')
    indices = sorted(groups[keyed])
    counts = {}
    for arm, series in groups.items():
        counts[arm] = {}
        for index, row in series.items():
            routes = row['routes']
            counts[arm][index] = dict(published=sum(r['published'] > 0 for r in routes),
                                      requested=sum(r['requested'] > 0 for r in routes),
                                      imported=sum(r['applied'] >= 0 for r in routes),
                                      effects=sum(max(r['applied'], 0) for r in routes))
    output = dict(runs=len(rows), keyed=counts[keyed])
    if not isinstance(indices[0], int):
        return output

    result = {}
    for arm, series in groups.items():
        one = {}
        for field in ('wall_ns', 'pure_check_ns', 'decoder_ns'):
            if not all(field in row for row in series.values()):
                continue
            one[field] = median(row[field] for row in series.values()) / 1e6
        if arm != 'ordinary':
            one['prepare_ns'] = median(row['packets'][2][-3] for row in series.values()) / 1e6
            one['prepare_ready_ns'] = median(row['packets'][2][-1] for row in series.values()) / 1e6
        result[arm] = one

    def phase(row, field):
        if field == 'prepare_ns':
            return row['packets'][2][-3]
        if field == 'prepare_ready_ns':
            return row['packets'][2][-1]
        return row[field]

    output['medians_ms'] = result
    output['paired_ms'] = {other: {field: estimate([phase(groups[keyed][i], field) -
                                                   phase(groups[other][i], field) for i in indices])
                                    for field in result[keyed].keys() & result[other].keys()}
                           for other in (baseline, 'ordinary')}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay_evaluator', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    base = runpy.run_path(str(args.replay_evaluator))
    rows = slots(args.report, base['runs'](args.report))
    result = summary(rows, base['estimate'])
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
