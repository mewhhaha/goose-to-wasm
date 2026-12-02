#!/usr/bin/env python3
"""Verify installed, ordered, and rejected first-worker layouts."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
checkpoints = [[0, 1028193, 1], [1, 1037136, 1]]


def load(name):
    report = json.loads((root / (name + '.json')).read_text())
    with gzip.open(root / (name + '.log.gz'), 'rb') as stream:
        log = stream.read().splitlines()
    for row in report['rows']:
        assert row['success'] and row['returncode'] == 0, row
        assert row['output'] == report['expected'][row['kind']], row
        assert row['warnings'] == report['expected']['warnings'], row
    return report, log


results = {}
expected = None
for variant, matrix in (('mirror', 'mirror-matrix'), ('links', 'links-proof'),
                        ('combined', 'combined-proof'), ('single', 'single-proof')):
    report, log = load(matrix)
    if expected is None:
        expected = report['expected']
    assert expected == report['expected']
    assert len(report['rows']) == 8
    installs = [row for row in report['rows'] if row['arm'] == 'install']
    assert {(row['kind'], row['jobs']) for row in installs} == {
        (kind, jobs) for kind in ('ir', 'wasm') for jobs in (1, 4, 8)
    }
    assert len(installs) == 6
    assert all(row['compile_installed'] and row['checkpoints'] == checkpoints for row in installs)
    trial, mixed = (row for row in report['rows'] if row['arm'] != 'install')
    assert trial['audits'] == [[39, 0], [37, 0]]
    assert mixed['audits'] == [[37, 0]]
    dense = [line.split() for line in log if line.startswith(b'LIVE_DENSE_FIELDS_BEGIN ')]
    assert len(dense) == (8 if variant in ('links', 'combined') else 0)
    assert all(int(row[2]) == 32 * int(row[1]) for row in dense)
    audit, _ = load(variant + '-audits')
    row, = audit['rows']
    assert not row['compile_installed'] and row['compile_audit'] == [40, 0]
    assert row['audits'] == [[39, 0], [37, 0]]
    results[variant] = {'compiler': report['compiler'], 'matrix': report['rows'], 'three_audits': row}

fallback, log = load('mirror-fallback')
row, = fallback['rows']
assert fallback['expected'] == expected
assert not row['compile_installed'] and row['checkpoints'] == checkpoints
assert b'NATIVE_WORKER_REJECTED 96 0' in log
assert any(line.startswith(b'LIVE_KEYED_HOLE 4 ') for line in log)
results['fallback'] = row
print(json.dumps(dict(expected=expected, **results), indent=2))
