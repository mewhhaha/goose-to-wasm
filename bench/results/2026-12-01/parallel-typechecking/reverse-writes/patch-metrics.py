#!/usr/bin/env python3
"""Verify frozen outputs and summarize peer readiness and patch comparisons."""
import argparse
import gzip
import json
from pathlib import Path
from statistics import median


def collect(report):
    result = json.loads(report.read_text())
    for row in result['rows']:
        assert row['success'], row
        assert row['output'] == result['expected'][row['kind']], row
        assert row['warnings'] == result['expected']['warnings'], row
        if row['arm'] == 'install':
            assert row['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]], row

    received = []
    with gzip.open(report.with_suffix('.log.gz'), 'rt') as trace:
        for line in trace:
            tag, *items = line.split()
            if tag == 'LIVE_REVERSE_NODE_ENTRY':
                rows, entry_ns = map(int, items)
                assert rows > 0
            elif tag == 'LIVE_REVERSE_NODE_PUBLISH':
                total, changed, publish_ns = map(int, items)
                assert total == changed == rows
            elif tag == 'LIVE_REVERSE_NODE_PREDICT':
                status, *values = items
                total, changed_input, externals, validate_ns = map(int, values)
                assert status == 'ready' and total == rows and changed_input == externals == 0
            elif tag == 'LIVE_REVERSE_TYPED_DEMAND':
                demand, ready, append_bytes, reader_type, sender_type, _ = map(int, items)
                assert 0 < ready < demand and reader_type == sender_type
                lead_ns = demand - ready
            elif tag == 'LIVE_REVERSE_NODE_ORACLE':
                total, exact, first_bad = map(int, items)
                assert total == exact == rows and first_bad == -1
                received.append(dict(rows=rows, entry_ns=entry_ns, publish_ns=publish_ns,
                                     validate_ns=validate_ns, lead_ns=lead_ns,
                                     appended_bytes=append_bytes))
    assert len(received) == sum(row['arm'] == 'install' for row in result['rows'])
    return received


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('reports', type=Path, nargs='+')
    args = parser.parse_args()
    runs = [row for report in args.reports for row in collect(report)]
    result = dict(runs=runs, median_ns={key: median(r[key] for r in runs)
                  for key in ('entry_ns', 'publish_ns', 'validate_ns', 'lead_ns')})
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
