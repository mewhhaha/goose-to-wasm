#!/usr/bin/env python3
"""Verify ordered acceptance and summarize the early checker result comparison."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median

ORDINARY = 'ordinary'
REPLAY = 'install-replay-scratch'
KEYED = 'install-replay-scratch-keyed'
GROUP = 'install-replay-scratch-group'
HOLD = 'install-replay-scratch-hold'


def rows_with_groups(report, rows):
    compiled = iter(rows)
    current = None
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as raw:
        for line in raw:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == 'RUN':
                current = next(compiled)
                assert parts[1:] == [str(current[k]) for k in ('arm', 'jobs', 'kind', 'round')]
                current['spans'] = {}
                current['parts'] = defaultdict(list)
            elif parts[0] == 'LIVE_CHECKPOINT_SPAN':
                name = parts[1]
                assert name not in current['spans']
                current['spans'][name] = list(map(int, parts[2:]))
            elif parts[0] == 'LIVE_PREFIX_PART':
                current['parts'][parts[1]].append(list(map(int, parts[2:])))
            elif parts[0] == 'LIVE_EARLY_GROUP_HOLD':
                began, finished = map(int, parts[1:])
                assert current['arm'] == HOLD and finished > began
                current['hold_ns'] = finished - began
            elif parts[0] in ('LIVE_EARLY_GROUP_APPLY', 'LIVE_EARLY_GROUP_CERTIFY',
                              'LIVE_EARLY_GROUP_COMPARE'):
                tag = parts[0].removeprefix('LIVE_EARLY_GROUP_').lower()
                assert tag not in current
                current[tag] = list(map(int, parts[1:]))
    assert next(compiled, None) is None
    for row in rows:
        assert ('hold_ns' in row) == (row['arm'] == HOLD)
        if row['arm'] != GROUP:
            assert not any(key in row for key in ('apply', 'certify', 'compare'))
            continue
        fn, started, published, requested, early, donor, words, ordered, first = row['compare']
        assert fn == 450156 and 0 < started < published and requested
        assert early == donor == 0 and words == ordered == 1777 and first == -1
        if 'apply' in row:
            assert row['certify'] == [fn, words, 1]
            used_fn, effects, offered, received = row['apply']
            assert used_fn == fn and effects == 441 and offered == published
            assert received >= requested >= offered
        else:
            assert 'certify' not in row
    return rows


def summary(rows, estimate):
    grouped = defaultdict(dict)
    for row in rows:
        index = row['round']
        if index < 0:
            index = f'{row["jobs"]}-{row["kind"]}'
        assert index not in grouped[row['arm']]
        grouped[row['arm']][index] = row
    hold_comparison = HOLD in grouped
    assert set(grouped) == ({REPLAY, GROUP, HOLD} if hold_comparison else {ORDINARY, REPLAY, KEYED, GROUP})
    assert all(arm.keys() == grouped[GROUP].keys() for arm in grouped.values())
    samples = sorted(grouped[GROUP])
    candidate = {}
    for index in samples:
        row = grouped[GROUP][index]
        _, began, ready, requested, *_ = row['compare']
        candidate[index] = dict(applied='apply' in row, precheck_ms=(ready-began)/1e6,
                                lead_ms=(requested-ready)/1e6)
    result = dict(runs=len(rows), candidate=candidate)
    if not isinstance(samples[0], int):
        return result

    def times(row):
        result = dict(cold_wall=row['wall_ns'])
        if 'pure_check_ns' in row:
            result['pure_check'] = row['pure_check_ns']
        if row['arm'] != ORDINARY:
            result['prepare_check'] = row['packets'][2][-3]
            for i, stage in enumerate(('open', 'complete', 'prepare')):
                result[f'{stage}_ready_relative_to_demand'] = row['packets'][i][-1]
            spans = row['spans']
            result['open_prefix_system'] = spans['first-prefix'][2]
            result['coordinator_through_open_join'] = spans['first-prefix'][0] + spans['first-join'][0]
            for part, spans_for_part in row['parts'].items():
                result[f'prefix_{part}_wall'] = sum(interval[0] for interval in spans_for_part)
                result[f'prefix_{part}_system'] = sum(interval[2] for interval in spans_for_part)
            result['coordinator_through_prepare_join'] = spans['prefix'][0] + spans['join'][0]
        return result

    values = {arm: {i: times(row) for i, row in series.items()} for arm, series in grouped.items()}
    row_fields = {arm: set.intersection(*(set(v) for v in group.values()))
                  for arm, group in values.items()}
    result['medians_ms'] = {
        arm: {k: median(row[k] for row in group.values()) / 1e6 for k in sorted(row_fields[arm])}
        for arm, group in values.items()
    }
    result['paired_ms'] = {
        arm: {field: estimate([values[GROUP][i][field] - values[arm][i][field] for i in samples])
              for field in sorted(row_fields[GROUP] & row_fields[arm])}
        for arm in grouped if arm != GROUP
    }
    if hold_comparison:
        result['median_hold_ms'] = median(row['hold_ns'] for row in grouped[HOLD].values()) / 1e6
        result['paired_hold_vs_replay_ms'] = {
            field: estimate([values[HOLD][i][field] - values[REPLAY][i][field] for i in samples])
            for field in sorted(row_fields[HOLD] & row_fields[REPLAY])
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay_evaluator', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    base = runpy.run_path(str(args.replay_evaluator))
    rows = rows_with_groups(args.report, base['runs'](args.report))
    args.output.write_text(json.dumps(summary(rows, base['estimate']), indent=2) + '\n')


if __name__ == '__main__':
    main()
