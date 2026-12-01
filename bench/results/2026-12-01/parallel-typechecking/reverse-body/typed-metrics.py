#!/usr/bin/env python3
"""Verify the frozen outputs and summarize live typed-row transfer traces."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median


def collect(path):
    report = json.loads(path.read_text())
    with gzip.open(path.with_suffix('.log.gz'), 'rt') as trace:
        lines = trace.readlines()
    for row in report['rows']:
        assert row['success'], row
        assert row['output'] == report['expected'][row['kind']], row
        assert row['warnings'] == report['expected']['warnings'], row
        if row['arm'] == 'install':
            assert row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]], row

    sends, demands, tables, specs = {}, [], {}, []
    for line in lines:
        tag, *items = line.split()
        if tag == 'LIVE_REVERSE_TYPED_SEND':
            role, begin, ready, size = map(int, items)
            assert role not in sends
            sends[role] = dict(duration_ns=ready - begin, ready_ns=ready, bytes=size)
        elif tag == 'LIVE_REVERSE_TYPED_DEMAND':
            at, ready, size, receiver_type, sender_type, _ = map(int, items)
            demands.append(dict(lead_ns=at - ready if ready else None,
                                bytes=size, same_type=sender_type == receiver_type))
        elif tag == 'LIVE_REVERSE_TYPED_SPEC':
            predicted, observed, identical = map(int, items)
            specs.append(dict(predicted=predicted, observed=observed, identical=identical))
        elif tag == 'LIVE_REVERSE_TYPED_AUDIT':
            table, *values = items
            fields = ('sender', 'receiver', 'canonical_ids', 'canonical_rows', 'relative_rows',
                      'external_rows', 'first_difference', 'first_shared_id_difference',
                      'first_differing_byte')
            assert table not in tables
            tables[table] = dict(zip(fields, map(int, values), strict=True))
    assert set(sends) == {0, 1}
    assert len(demands) == len(specs) == 1
    assert len(tables) == 8
    for table in tables.values():
        assert table['sender'] == table['receiver'] == table['canonical_ids']
    demand, spec = demands[0], specs[0]
    assert demand['lead_ns'] > 0 and demand['same_type'] and demand['bytes'] == sends[0]['bytes']
    assert spec['predicted'] == spec['observed'] == spec['identical'] == tables['specializations']['sender']
    return dict(report=path.name, sender=sends[0], receiver=sends[1], demand=demand,
                rows=tables, receiver_specializations=spec)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('reports', type=Path, nargs='+')
    args = parser.parse_args()
    runs = [collect(path) for path in args.reports]
    args.output.write_text(json.dumps(dict(
        samples=runs, median_lead_ns=median(run['demand']['lead_ns'] for run in runs),
        median_publish_ns=median(run['sender']['duration_ns'] for run in runs),
    ), indent=2) + '\n')


if __name__ == '__main__':
    main()
