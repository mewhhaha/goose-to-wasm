#!/usr/bin/env python3
"""Check exact output after rejecting prepare and with three installs."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
checkpoints = [[0, 1028193, 1], [1, 1037136, 1]]


def load(name):
    return json.loads((root / (name + '.json')).read_text())


def log(name):
    with gzip.open(root / (name + '.log.gz'), 'rb') as stream:
        return stream.read().splitlines()


def check(row, expected):
    assert row['returncode'] == 0, row
    assert row['output'] == expected[row['kind']], row
    assert row['warnings'] == expected['warnings'], row
    assert row['compile_installed'] and row['checkpoints'] == checkpoints, row


control = load('three-proof')
expected = control['expected']
installs = [row for row in control['rows'] if row['arm'] == 'install']
assert len(installs) == 6 and len(control['rows']) == 8
for row in installs:
    check(row, expected)
    assert row['success'], row
assert {(row['jobs'], row['kind']) for row in installs} == {
    (jobs, kind) for jobs in (1, 4, 8) for kind in ('wasm', 'ir')
}
trial, mixed = (row for row in control['rows'] if row['arm'] != 'install')
assert trial['success'] and trial['audits'] == [[39, 0], [37, 0]]
assert mixed['success'] and mixed['audits'] == [[37, 0]]

fallback = []
for jobs, kind in sorted((row['jobs'], row['kind']) for row in installs):
    name = 'guarded' if (jobs, kind) == (8, 'wasm') else f'fallback-{jobs}-{kind}'
    report = load(name)
    assert report['expected'] == expected and report['compiler'] == control['compiler']
    row, = report['rows']
    assert (row['jobs'], row['kind']) == (jobs, kind)
    check(row, expected)
    # The four-install runner marks intentional rejection as a missed install.
    assert not row['success'] and len(row['packets']) == 4
    trace = log(name)
    for fn in (b'324154', b'323879'):
        assert b'LIVE_FRONTIER_OFFER_PREPARE ' + fn + b' 1' in trace
        assert b'LIVE_FRONTIER_USE_PREPARE ' + fn in trace
        assert sum(line.startswith(b'LIVE_FRONTIER_IMPORT ' + fn + b' ') for line in trace) == 2
    assert b'LIVE_PREP_SPEC_COUNT 3013 3355' in trace and b'LIVE_PREP_SPEC_REJECT' in trace
    assert not any(line.startswith((b'NATIVE_WORKER_DIAGNOSTIC', b'LIVE_FRONTIER_DECLINED',
                                    b'LIVE_PREP_COPY_REJECT')) for line in trace)
    fallback.append(row)
print(json.dumps(dict(expected=expected, compiler=control['compiler'],
                      three_installs=installs, prepare_fallback=fallback), indent=2))
