#!/usr/bin/env python3
"""Verify the frozen Blot2 outputs and compare selective checker joins."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def collect(report, verified):
    rows = iter(verified(report))
    grouped = defaultdict(dict)
    for line in gzip.open(report.with_suffix('.log.gz'), 'rt'):
        words = line.split()
        if not words:
            continue
        tag, *parts = words
        if tag == 'RUN':
            row = next(rows)
            assert parts == [str(row[k]) for k in ('arm', 'jobs', 'kind', 'round')]
            arm = row['arm']
            index = row['round'] if row['round'] >= 0 else f'{row["jobs"]}-{row["kind"]}'
            assert index not in grouped[arm]
            spans, metrics, modes = {}, {}, {}
            grouped[arm][index] = {'metrics': metrics, 'modes': modes}
            metrics['wall'] = row['wall_ns']
            metrics['cpu_pressure'] = row['cpu_pressure_us'] * 1000
            for key in ('pure_check_ns', 'lifetime_ns'):
                if key in row:
                    metrics[key.removesuffix('_ns')] = row[key]
            if arm != 'ordinary':
                assert len(row['packets']) == 3
                for stage, packet in zip(('open', 'complete', 'prepare'), row['packets'], strict=True):
                    metrics[f'{stage}_body'] = packet[-3]
                    metrics[f'{stage}_ready'] = packet[-1]
        elif tag == 'LIVE_CHECKPOINT_SPAN':
            stage, elapsed, user, system, minor = parts
            assert stage not in spans
            spans[stage] = int(elapsed)
            if stage == 'first-join':
                metrics['through_first_join'] = spans['first-prefix'] + spans[stage]
                metrics['first_join'] = spans[stage]
            if stage == 'join':
                metrics['through_final_join'] = spans['prefix'] + spans[stage]
        elif tag == 'LIVE_DUAL_SNAPSHOT':
            metrics['snapshot_setup'] = int(parts[0])
        elif tag == 'LIVE_HYBRID_COPIED':
            modes['copied_pages'] = int(parts[0])
        elif tag in ('LIVE_ARENA_BORROW', 'LIVE_ARENA_PARTIAL'):
            assert 'borrowed' not in modes
            modes['borrowed'] = list(map(int, parts[:2]))
        elif tag == 'LIVE_EARLY_ROOT_IMAGE':
            metrics['helper_remap'] = int(parts[0])
        elif tag == 'LIVE_EARLY_GROUP_APPLY':
            _, effects, offered, demand = map(int, parts)
            modes['effects_used'] = effects
            metrics['early_group_lead'] = demand - offered
        elif tag == 'LIVE_EARLY_GROUP_CERTIFY':
            assert modes['effects_used'] > 0 and parts[-1] == '1'
            modes['group_certified'] = True
        elif tag == 'LIVE_STABLE_SCOPE_PREFIX':
            modes['stable_scopes'] = modes.get('stable_scopes', 0) + 1
        elif tag == 'LIVE_SCOPE_WRITER':
            modes['scope_writers'] = modes.get('scope_writers', 0) + 1
        elif tag == 'LIVE_MERGE_PART':
            stage, phase, detail, elapsed = parts
            value = int(elapsed)
            metrics['joins'] = metrics.get('joins', 0) + value
            if (phase, detail) == ('rows', '30') or phase == 'wait_scopes':
                metrics['scope_on_coordinator'] = metrics.get('scope_on_coordinator', 0) + value
    assert next(rows, None) is None
    for series in grouped.values():
        for data in series.values():
            assert data['modes'].get('group_certified', False) == ('effects_used' in data['modes'])
    return grouped


def summary(groups, estimate, baselines):
    first = next(iter(groups.values()))
    assert first and all(rows.keys() == first.keys() for rows in groups.values())
    result = {'runs': sum(len(rows) for rows in groups.values()),
              'paths': {arm: {i: data['modes'] for i, data in rows.items()} for arm, rows in groups.items()}}
    if isinstance(next(iter(first)), str):
        return result
    common = {arm: set.intersection(*(set(data['metrics']) for data in rows.values()))
              for arm, rows in groups.items()}
    for arm, rows in groups.items():
        fields = sorted(common[arm])
        medians = {field: median(row['metrics'][field] for row in rows.values()) / 1e6 for field in fields}
        paired = {}
        for baseline in baselines:
            if baseline == arm:
                continue
            assert baseline in groups
            reference = groups[baseline]
            paired[baseline] = {
                field: estimate([row['metrics'][field] - reference[i]['metrics'][field]
                                 for i, row in rows.items()])
                for field in sorted(common[baseline] & common[arm])
            }
        result[arm] = {'medians_ms': medians, 'paired_ms': paired}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evaluator', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--baseline', action='append',
                        default=['ordinary', 'install-replay-scratch-keyed'])
    args = parser.parse_args()
    base = runpy.run_path(str(args.evaluator))
    result = summary(collect(args.report, base['runs']), base['estimate'], args.baseline)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
