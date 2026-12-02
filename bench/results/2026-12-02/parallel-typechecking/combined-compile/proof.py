#!/usr/bin/env python3
"""Check all three actual installs, each ordered table audit and exact output."""
import gzip
import json
from pathlib import Path
import sys


directory = Path(sys.argv[1])
tables = {'wasm': [39, 37], 'ir': [40, 38]}
targets = [1028193, 1037136]
marker = b'LIVE_COMBINED_COMPILE_INSTALLED\n'


def run(name):
    prefix = directory / name
    data = json.loads(prefix.with_suffix('.json').read_text())
    with gzip.open(prefix.with_suffix('.log.gz'), 'rb') as stream:
        return data, stream.read().splitlines(keepends=True)


def check(row, data):
    assert row['returncode'] == 0 and row['success'], row
    assert row['output'] == data['expected'][row['kind']], row
    assert row['warnings'] == data['expected']['warnings'], row


dense = []
for mode in ('trial', 'install'):
    installed = mode == 'install'
    for kind in ('ir', 'wasm'):
        for jobs in (1, 4, 8):
            data, lines = run(f'dense-{mode}-{kind}-{jobs}')
            row, = data['rows']
            check(row, data)
            assert lines.count(marker) == 1, (mode, kind, jobs)
            assert row['checkpoints'] == [[i, target, int(installed)] for i, target in enumerate(targets)]
            assert row['audits'] == ([] if installed else [[n, 0] for n in tables[kind]])
            dense.append(dict(row, compile_installed=True))

data, _ = run('mirror-matrix')
guarded = data['rows']
for row in guarded:
    check(row, data)
    assert row['compile_installed'], row
assert len(guarded) == 8

audit, lines = run('dense-three-audits')
audited, = audit['rows']
check(audited, audit)
assert marker not in lines and audited['compile_audit'] == [40, 0]
assert audited['audits'] == [[39, 0], [37, 0]]

prediction, lines = run('predict-matrix')
predicted = prediction['rows']
assert len(predicted) == 8 and lines.count(b'LIVE_PAYLOAD_PREDICTION_USED\n') == 8
for row in predicted:
    check(row, prediction)
    assert row['compile_installed'], row
assert [(row['jobs'], row['kind']) for row in predicted if row['arm'] == 'install'] == [
    (1, 'wasm'), (1, 'ir'), (4, 'wasm'), (4, 'ir'), (8, 'wasm'), (8, 'ir'),
]

rejection, lines = run('predict-reject')
rejected, = rejection['rows']
check(rejected, rejection)
assert rejected['compile_installed'] and not rejected['checkpoints']
assert b'LIVE_PAYLOAD_ROOT_REJECT\n' in lines
print(json.dumps({
    'compiler': data['compiler'], 'expected': data['expected'], 'affinity': data['affinity'],
    'dense': dense, 'guarded': guarded, 'three_audits': audited,
    'prediction_compiler': prediction['compiler'], 'prediction': predicted,
    'prediction_rejected': rejected,
}, indent=2))
