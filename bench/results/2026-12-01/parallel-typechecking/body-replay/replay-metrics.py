#!/usr/bin/env python3
"""Verify the frozen outputs and estimate matched cold and local replay savings."""
import argparse
import gzip
import json
from pathlib import Path
import random
from statistics import median


def quantile(values, q):
    ordered = sorted(values)
    index = min(int(len(ordered) * q), len(ordered) - 1)
    return ordered[index]


def stats(values, bootstrap=False):
    evidence = dict(samples=len(values), median_ms=median(values),
                    min_ms=min(values), max_ms=max(values))
    if bootstrap:
        rng = random.Random(441229)
        n = len(values)
        draws = [median(rng.choices(values, k=n)) for _ in range(10_000)]
        evidence.update(wins=sum(x < 0 for x in values),
                        paired_interval_ms=[quantile(draws, 0.025), quantile(draws, 0.975)])
    return evidence


def trace_rows(path):
    markers = {}
    point = None
    with gzip.open(path.with_suffix('.log.gz'), 'rt') as trace:
        for line in trace:
            tokens = line.split()
            if not tokens:
                continue
            tag = tokens[0]
            if tag == 'RUN':
                point = tuple(tokens[1:])
                assert point not in markers
                markers[point] = {}
            elif tag in ('LIVE_REPLAY_INSTALLED', 'LIVE_REPLAY_PHASES', 'LIVE_REPLAY_CHECKED',
                         'LIVE_REVERSE_NODE_PREDICT'):
                assert tag not in markers[point]
                markers[point][tag] = tokens[1:]
    return markers


def build(path):
    report = json.loads(path.read_text())
    marks = trace_rows(path)
    samples = {}
    for row in report['rows']:
        assert row['success'], row
        assert row['output'] == report['expected'][row['kind']], row
        assert row['warnings'] == report['expected']['warnings'], row
        arm = row['arm']
        key = (arm, str(row['jobs']), row['kind'], str(row['round']))
        mark = marks[key]
        if arm != 'ordinary':
            assert row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]], row
        row = dict(row)
        row['installed'] = installed = mark.get('LIVE_REPLAY_INSTALLED')
        if installed:
            node, duration, events, sites = map(int, installed)
            assert node == 441229 and events == 132 and sites == 218
            status, rows, errors, external, guard_ns = mark['LIVE_REVERSE_NODE_PREDICT']
            assert status == 'ready' and int(rows) == 5162 and int(errors) == int(external) == 0
            row['receive_ms'] = (duration + int(guard_ns)) / 1e6
            row['phases_ms'] = [int(x) / 1e6 for x in mark['LIVE_REPLAY_PHASES']]
        if 'LIVE_REPLAY_CHECKED' in mark:
            row['check_ms'] = int(mark['LIVE_REPLAY_CHECKED'][0]) / 1e6
        samples[key] = row
    return samples


def summarize_cold(samples):
    arms = ('ordinary', 'install', 'install-replay')
    data = {}
    for arm in arms:
        runs = [r for (a, _, _, _), r in samples.items() if a == arm and r['round'] >= 0]
        data[arm] = {r['round']: r for r in runs}
    ordinary, prior, replay = (data[arm] for arm in arms)
    assert ordinary.keys() == prior.keys() == replay.keys()
    ready = {i: row for i, row in replay.items() if row['installed']}
    assert ready
    out = {'bypasses': len(ready), 'replay_runs': len(replay), 'wall': {arm: stats([r['wall_ns'] / 1e6 for r in rows.values()])
                    for arm, rows in data.items()}}
    for arm in ('ordinary', 'install'):
        base = data[arm]
        out['replay_vs_' + arm] = stats(
            [(r['wall_ns'] - base[i]['wall_ns']) / 1e6 for i, r in replay.items()], True)
    out['local_checker'] = stats([r['check_ms'] for r in prior.values()])
    out['local_replay_with_node_guard'] = stats([r['receive_ms'] for r in ready.values()])
    out['local_replay_vs_check'] = stats(
        [r['receive_ms'] - prior[i]['check_ms'] for i, r in ready.items()], True)
    out['replay_phases_ms'] = [
        median(r['phases_ms'][phase] for r in ready.values()) for phase in range(3)]
    # Packet fields match the existing runner's LIVE_PACKET field order.
    # The second packet is the one carrying the reverse replay's result.
    ninth = [(r['packets'][1][-1] - prior[i]['packets'][1][-1]) / 1e6
             for i, r in replay.items()]
    out['complete_packet_relative_to_prior'] = stats(ninth, True)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--proof', action='store_true')
    parser.add_argument('--additional-proof', type=Path, action='append', default=[])
    args = parser.parse_args()
    samples = build(args.report)
    if args.proof:
        installs = [r for r in samples.values() if r['arm'] == 'install']
        assert len(samples) == 12 and len(installs) == 6
        extra = [row for report in args.additional_proof for row in build(report).values()]
        passed = [r for r in installs + extra if r['installed']]
        assert {(r['jobs'], r['kind']) for r in passed} == {
            (jobs, kind) for jobs in (1, 4, 8) for kind in ('ir', 'wasm')}
        result = dict(outputs=len(samples) + len(extra), bypasses=len(passed), jobs=[1, 4, 8],
                      correct_fallbacks=sum(not r['installed'] for r in installs + extra))
    else:
        result = summarize_cold(samples)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
