#!/usr/bin/env python3
"""Compare compiler modes within matched benchmark rounds."""
import argparse
import gzip
import json
from pathlib import Path
import random
from statistics import median


def paired_stats(differences):
    randomizer = random.Random(42)
    distribution = sorted(median(randomizer.choices(differences, k=len(differences)))
                          for _ in range(10_000))
    return dict(pairs=len(differences), median_ms=round(median(differences), 3),
                interval_ms=[round(distribution[i], 3) for i in (250, 9749)],
                wins=sum(difference < 0 for difference in differences))


def join_times(trace_path):
    rounds = {}
    pending = 0
    checkpoints = {1028193: 'open', 1037136: 'complete', 1028544: 'prepare'}
    with gzip.open(trace_path, 'rt') as trace:
        for line in trace:
            parts = line.split()
            if parts and parts[0] == 'RUN':
                _, arm, jobs, kind, index = parts
                observed = rounds.setdefault((arm, int(index)), {})
                pending = 0
            elif line.startswith('LIVE_MERGE_PART '):
                _, stage, phase, detail, elapsed = parts
                if phase in ('ownership', 'handoff', 'node_apply', 'close'):
                    pending += int(elapsed)
            elif line.startswith('LIVE_STATE_PROJECT '):
                pending += sum(map(int, parts[1:]))
            elif line.startswith('LIVE_STREAM_ACCEPT '):
                observed[checkpoints[int(parts[2])] + '_join_ns'] = pending
                pending = 0
    for joins in rounds.values():
        if 'complete_join_ns' in joins:
            joins['early_joins_ns'] = joins['open_join_ns'] + joins['complete_join_ns']
    return rounds


def summarize(path, trace_path):
    data = json.loads(path.read_text())
    joins = join_times(trace_path) if trace_path else {}
    by_arm = {}
    for row in data['rows']:
        if row['round'] < 0:
            continue
        if not row['success']:
            raise ValueError(f"{path}: {row['arm']} failed round {row['round']}")
        by_arm.setdefault(row['arm'], {})[row['round']] = {
            **row, **joins.get((row['arm'], row['round']), {}),
        }
    ordinary = by_arm['ordinary']
    results = {}
    for arm, runs in by_arm.items():
        fields = ['wall_ns', 'pure_check_ns', 'lifetime_ns',
                  'open_join_ns', 'complete_join_ns', 'early_joins_ns', 'prepare_join_ns']
        timings = {}
        for field in fields:
            if all(row.get(field, 0) > 0 for row in runs.values()):
                timings[field.removesuffix('_ns')] = round(
                    median(row[field] for row in runs.values()) / 1e6, 3)
        pairings = {}
        for control in dict.fromkeys(('ordinary', 'install', arm.removesuffix('-prepare-at-demand'))):
            if control not in by_arm or arm == control:
                continue
            reference = by_arm[control]
            comparisons = {}
            for field in fields:
                if all(field in row and field in reference[index] for index, row in runs.items()):
                    differences = [(row[field] - reference[index][field]) / 1e6
                                   for index, row in runs.items()]
                    comparisons[field.removesuffix('_ns')] = paired_stats(differences)
            pairings[control] = comparisons
        if set(runs) != set(ordinary):
            raise ValueError(f'{path}: {arm} missing rounds')
        results[arm] = dict(median_ms=timings, against=pairings,
                            median_pressure_us=int(median(row['cpu_pressure_us'] for row in runs.values())))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('measurements', type=Path)
    parser.add_argument('--trace', type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.measurements, args.trace), indent=2))
