#!/usr/bin/env python3
"""Verify the guarded first image and split encoder against frozen Blot2."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
checkpoints = [[0, 1028193, 1], [1, 1037136, 1]]


def load(name):
    report = json.loads((root / f'{name}.json').read_text())
    with gzip.open(root / f'{name}.log.gz', 'rb') as stream:
        log = stream.read().splitlines()
    for row in report['rows']:
        assert row['success'] and row['returncode'] == 0, row
        assert row['output'] == report['expected'][row['kind']], row
        assert row['warnings'] == report['expected']['warnings'], row
    return report, log


def verify(name, changed):
    report, log = load(name)
    installs = [row for row in report['rows'] if row['arm'] == 'install']
    assert {(row['kind'], row['jobs']) for row in installs} == {
        (kind, jobs) for kind in ('ir', 'wasm') for jobs in (1, 4, 8)
    }
    assert len(installs) == 6
    assert all(row['compile_installed'] and row['checkpoints'] == checkpoints for row in installs)
    assert len([line for line in log if line.startswith(changed)]) >= 6
    trial, mixed = (row for row in report['rows'] if row['arm'] != 'install')
    assert trial['audits'] == [[39, 0], [37, 0]]
    assert mixed['audits'] == [[37, 0]]
    return report


image = verify('image-proof', b'LIVE_FIRST_WORKER_IMAGE ')
split = verify('split-proof', b'LIVE_NODE_DIRECTORY 0 worker ')
for name in ('image-three-audits', 'split-three-audits'):
    report, _ = load(name)
    row, = report['rows']
    assert not row['compile_installed'] and row['compile_audit'] == [40, 0]
    assert row['audits'] == [[39, 0], [37, 0]]

rejection, log = load('image-reject')
row, = rejection['rows']
assert not row['compile_installed'] and row['checkpoints'] == checkpoints
assert any(line.startswith(b'LIVE_KEYED_HOLE 4 ') for line in log)
assert b'NATIVE_WORKER_REJECTED 96 0' in log
assert image['expected'] == split['expected'] == rejection['expected']
print(json.dumps(dict(compiler=image['compiler'], expected=image['expected'],
                      image_matrix=image['rows'], split_matrix=split['rows'],
                      image_rejection=row), indent=2))
