#!/usr/bin/env python3
"""Verify projected codec replays and summarize their paired timings."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import median


def summarize(rows, estimate):
    selected, previous, ordinary, pipeline = (
        'install-replay-scratch', 'install-replay', 'ordinary', 'install')
    arms = (ordinary, pipeline, previous, selected)
    by_arm = {arm: {row['round']: row for row in rows if row['arm'] == arm} for arm in arms}
    indices = sorted(by_arm[selected])
    assert indices == sorted(by_arm[ordinary]) == sorted(by_arm[pipeline]) == sorted(by_arm[previous])
    assert indices and len(rows) == len(indices) * len(arms)
    assert all(row['kind'] == 'wasm' and row['jobs'] == 8 for row in rows)
    local = {}
    for fn in (595523, 596370):
        samples, checked, copied = [], [], []
        for i in indices:
            replay = by_arm[selected][i]['bodies'][fn]
            fallback = by_arm[pipeline][i]['bodies'][fn]
            if 'installed' not in replay:
                assert 'check_ns' in replay
                continue
            assert 'check_ns' in fallback
            staged = replay['installed'][1] + replay['node_inputs'][3]
            checked.append(fallback['check_ns'][0])
            copied.append(staged)
            samples.append(staged - fallback['check_ns'][0])
        if samples:
            local[fn] = dict(delta=estimate(samples),
                             check_ms=median(checked) / 1e6,
                             replay_ms=median(copied) / 1e6)
        else:
            local[fn] = {'hits': 0}
    pure = {}
    if all('pure_check_ns' in row for row in rows):
        pure = dict(medians_ms={arm: median(row['pure_check_ns'] for row in series.values()) / 1e6
                                 for arm, series in by_arm.items()},
                    delta={base: estimate([by_arm[selected][i]['pure_check_ns'] -
                                           by_arm[base][i]['pure_check_ns'] for i in indices])
                           for base in (ordinary, previous)})
    return dict(local=local, pure_check=pure, wall_ms={arm: median(row['wall_ns'] for row in series.values()) / 1e6
                                      for arm, series in by_arm.items()},
                wall_vs={base: estimate([by_arm[selected][i]['wall_ns'] - by_arm[base][i]['wall_ns']
                                        for i in indices]) for base in (ordinary, previous)},
                receipts={arm: [sum('installed' in body for body in row['bodies'].values())
                                for row in by_arm[arm].values()] for arm in (previous, selected)})


def proof(rows):
    results = {}
    for row in rows:
        mode = row['arm']
        key = f'{row["jobs"]}-{row["kind"]}'
        attached = results.setdefault(mode, {})
        assert key not in attached
        attached[key] = sorted(fn for fn, body in row['bodies'].items() if 'installed' in body)
    expected = {f'{jobs}-{kind}' for jobs in (1, 4, 8) for kind in ('ir', 'wasm')}
    assert all(results[mode].keys() == expected for mode in results)
    return dict(outputs=len(rows), receipts=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay_evaluator', type=Path)
    parser.add_argument('mode', choices=('stage', 'cold', 'proof'))
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    base = runpy.run_path(str(args.replay_evaluator))
    rows = base['runs'](args.report)
    if args.mode == 'stage':
        result = [row['bodies'] for row in base['staged'](rows)]
    elif args.mode == 'cold':
        result = summarize(rows, base['estimate'])
    else:
        result = proof(rows)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
