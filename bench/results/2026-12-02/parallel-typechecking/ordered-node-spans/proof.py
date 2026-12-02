#!/usr/bin/env python3
"""Verify node publication across all worker counts and ordered audits."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
expected_checkpoints = [[0, 1028193, 1], [1, 1037136, 1]]


def load(name):
    report = json.loads((root / (name + '.json')).read_text())
    for row in report['rows']:
        assert row['success'] and row['returncode'] == 0, row
        assert row['output'] == report['expected'][row['kind']], row
        assert row['warnings'] == report['expected']['warnings'], row
    return report


matrix = load('matrix')
installs = [r for r in matrix['rows'] if r['arm'] == 'install']
assert len(matrix['rows']) == 8 and len(installs) == 6
assert {(r['jobs'], r['kind']) for r in installs} == {
    (jobs, kind) for jobs in (1, 4, 8) for kind in ('ir', 'wasm')
}
assert all(r['compile_installed'] and r['checkpoints'] == expected_checkpoints for r in installs)
left, right = (r for r in matrix['rows'] if r['arm'] != 'install')
assert left['audits'] == [[39, 0], [37, 0]]
assert right['audits'] == [[37, 0]]

audits = load('audits')
audit, = audits['rows']
assert audits['expected'] == matrix['expected']
assert not audit['compile_installed'] and audit['compile_audit'] == [40, 0]
assert audit['audits'] == [[39, 0], [37, 0]]

fallback = load('fallback')
row, = fallback['rows']
assert fallback['expected'] == matrix['expected']
assert not row['compile_installed'] and row['checkpoints'] == expected_checkpoints
with gzip.open(root / 'fallback.log.gz', 'rb') as stream:
    lines = stream.read().splitlines()
assert b'NATIVE_WORKER_REJECTED 96 0' in lines
assert any(line.startswith(b'LIVE_KEYED_HOLE 4 ') for line in lines)

print(json.dumps(dict(expected=matrix['expected'], compiler=matrix['compiler'],
                      installs=installs, ordered_audit=audit, fallback=row), indent=2))
