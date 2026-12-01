#!/usr/bin/env python3
"""Verify live row, tape and compiler outputs for staged and installed batches."""
import argparse
import gzip
import json
from pathlib import Path
import random
from statistics import median


def runs(report):
    result = json.loads(report.read_text())
    rows = result['rows']
    compiled = iter(rows)
    current, receiver = None, None
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as raw:
        for line in raw:
            parts = line.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == 'RUN':
                current = next(compiled)
                assert parts[1:] == [str(current[k]) for k in ('arm', 'jobs', 'kind', 'round')]
                assert current['success'], current
                assert current['output'] == result['expected'][current['kind']]
                assert current['warnings'] == result['expected']['warnings']
                if current['arm'] != 'ordinary':
                    assert current['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]]
                current['bodies'] = {}
                receiver = None
            elif tag == 'LIVE_BATCH_FRAME' and parts[1] == '1':
                receiver = int(parts[2])
                current['bodies'][receiver] = {}
            elif receiver is not None:
                body = current['bodies'][receiver]
                fields = {
                    'LIVE_REPLAY_CHECKED': 'check_ns', 'LIVE_REPLAY_INSTALLED': 'installed',
                    'LIVE_REPLAY_PHASES': 'phases', 'LIVE_REPLAY_PREFLIGHT': 'preflight',
                    'LIVE_REPLAY_ORACLE': 'oracle', 'LIVE_REVERSE_NODE_ORACLE': 'nodes',
                    'LIVE_REVERSE_TYPED_SPEC': 'specs',
                }
                if tag in fields:
                    body[fields[tag]] = list(map(int, parts[1:]))
                elif tag == 'LIVE_REVERSE_NODE_PREDICT':
                    body['node_status'] = parts[1]
                    body['node_inputs'] = list(map(int, parts[2:]))
    assert next(compiled, None) is None
    return rows


def staged(rows):
    for row in rows:
        for body in row['bodies'].values():
            oracle = body.get('oracle')
            nodes = body.get('nodes')
            specs = body.get('specs')
            if not (oracle and nodes and specs and body['node_status'] == 'ready'):
                body['passed'] = False
                continue
            table_diffs, events, predicted, event_diffs, sites, predicted_sites, site_diffs = oracle
            node_count, exact, first_diff = nodes
            expected_specs, observed_specs, exact_specs = specs
            body['passed'] = (table_diffs == event_diffs == site_diffs == 0 and
                              events == predicted and sites == predicted_sites and
                              node_count == exact and first_diff == -1 and
                              expected_specs == observed_specs == exact_specs)
    return rows


def estimate(values_ns):
    values = [value / 1e6 for value in values_ns]
    n = len(values)
    rng = random.Random(441229)
    samples = sorted(median(rng.choices(values, k=n)) for _ in range(10_000))
    return dict(count=n, median_ms=median(values), wins=sum(v < 0 for v in values),
                interval_ms=[samples[250], samples[9750]])


def cold(rows):
    arms = ('ordinary', 'install', 'install-replay')
    by_arm = {arm: {r['round']: r for r in rows if r['arm'] == arm} for arm in arms}
    a, b, c = (by_arm[arm] for arm in arms)
    assert a.keys() == b.keys() == c.keys() and a
    results = dict(medians={arm: median(row['wall_ns'] / 1e6 for row in by_arm[arm].values())
                            for arm in arms}, bodies={}, deltas={})
    for arm, base in zip(arms, (a, b), strict=False):
        results['deltas'][arm] = estimate([r['wall_ns'] - base[i]['wall_ns'] for i, r in c.items()])
    body_pairs, total = {}, []
    for i, row in c.items():
        delta = 0
        for fn, body in row['bodies'].items():
            baseline = b[i]['bodies'].get(fn, {})
            if 'installed' not in body or 'check_ns' not in baseline:
                continue
            spent = body['installed'][1] + body['node_inputs'][3]
            diff = spent - baseline['check_ns'][0]
            body_pairs.setdefault(fn, []).append(diff)
            delta += diff
        total.append(delta)
    results['bodies'] = {fn: estimate(values) for fn, values in sorted(body_pairs.items())}
    results['combined_local'] = estimate(total)
    results['hits_per_round'] = [sum('installed' in body for body in row['bodies'].values())
                                 for row in c.values()]
    results['complete_ready_delta'] = estimate([row['packets'][1][-1] - b[i]['packets'][1][-1]
                                                for i, row in c.items()])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('stage', 'cold', 'proof'))
    parser.add_argument('output', type=Path)
    parser.add_argument('reports', type=Path, nargs='+')
    args = parser.parse_args()
    rows = [r for report in args.reports for r in runs(report)]
    if args.mode == 'stage':
        result = staged(rows)
        result = [row['bodies'] for row in result]
    elif args.mode == 'cold':
        result = cold(rows)
    else:
        result = dict(outputs=len(rows), used={
            f'{row["jobs"]}-{row["kind"]}': [fn for fn, body in row['bodies'].items() if 'installed' in body]
            for row in rows if row['arm'] == 'install'})
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
