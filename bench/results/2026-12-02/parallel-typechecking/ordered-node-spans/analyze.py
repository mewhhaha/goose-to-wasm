#!/usr/bin/env python3
"""Compare matched timing rounds and validate all three node publications."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def observe(report):
    results = json.loads(report.read_bytes())
    arms = defaultdict(dict)
    for row in results['rows']:
        installed = row['arm'].startswith('install')
        assert row['success'] and row['returncode'] == 0, row
        assert row['output'] == results['expected']['wasm'] and row['warnings'] == results['expected']['warnings'], row
        assert row['compile_installed'] == installed
        assert row['checkpoints'] == ([[0, 1028193, 1], [1, 1037136, 1]] if installed else []), row
        arm = arms[row['arm']]
        assert row['round'] not in arm
        arm[row['round']] = record = {'wall': row['wall_ns'] / 1e6}
        if installed:
            for body, packet in zip(('compile', 'initOpen', 'complete'), row['packets'], strict=True):
                record[f'{body}_ready'] = packet[-1] / 1e6
        for name in ('pure_check', 'lifetime'):
            if name + '_ns' in row:
                record[name] = row[name + '_ns'] / 1e6

    record = None
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as stream:
        for line in stream:
            fields = line.split()
            if not fields:
                continue
            if fields[0] == 'RUN':
                record = arms[fields[1]][int(fields[4])]
                chapter = 0
            elif fields[0] == 'LIVE_NODE_PROJECT':
                assert record is not None, line
                name = ('compile', 'initOpen', 'complete')[chapter]
                for key, raw in zip(('map', 'prefix', 'append'), (fields[4], fields[6], fields[7]), strict=True):
                    record[f'{name}_node_{key}'] = int(raw) / 1e6
                chapter += 1
            elif fields[0] == 'LIVE_MERGE_PART' and fields[2] == 'join_concurrent':
                assert record is not None and chapter, line
                name = ('compile', 'initOpen', 'complete')[chapter - 1]
                record[f'{name}_wait_writers'] = int(fields[-1]) / 1e6
            elif fields[0] == 'LIVE_CHECKPOINT_SPAN':
                name = fields[1]
                if name in ('prefix', 'join') and name in record:
                    record[f'compile_{name}'] = record[name]
                record[name] = int(fields[2]) / 1e6
    for name, rounds in arms.items():
        for record in rounds.values():
            if name.startswith('install'):
                for section in ('prefix', 'append', 'map'):
                    record['all_' + section] = sum(record[f'{body}_node_{section}']
                                                  for body in ('compile', 'initOpen', 'complete'))
                record['apply'] = record['all_prefix'] + record['all_append']
                if all(join in record for join in ('compile_join', 'first-join', 'join')):
                    record['all_joins'] = record['compile_join'] + record['first-join'] + record['join']
            if 'prefix' in record and 'join' in record:
                record['through_complete'] = record['prefix'] + record['join']
    return arms


def compare(arms, paired_stats):
    summary = {}
    for name, measurements in arms.items():
        keys = set.intersection(*(set(record) for record in measurements.values()))
        row = summary[name] = dict(rounds=len(measurements), median_ms={
            key: round(median(record[key] for record in measurements.values()), 3)
            for key in sorted(keys)
        })
        for baseline in ('ordinary', 'ordinary-reference', 'install'):
            if baseline not in arms or baseline == name:
                continue
            base = arms[baseline]
            common = keys & set.intersection(*(set(record) for record in base.values()))
            assert measurements.keys() == base.keys()
            row['vs_' + baseline] = {
                key: paired_stats([record[key] - base[index][key] for index, record in measurements.items()])
                for key in sorted(common)
            }
    return summary


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('paired_helper', type=Path)
args = parser.parse_args()
paired_stats = runpy.run_path(str(args.paired_helper))['paired_stats']
print(json.dumps(compare(observe(args.report), paired_stats), indent=2))
