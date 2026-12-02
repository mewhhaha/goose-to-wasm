#!/usr/bin/env python3
"""Verify the frozen Blot2 proofs and combine their records."""
import gzip
import json
from pathlib import Path
import re
import sys


directory = Path(sys.argv[1])
first, second = 1028193, 1037136
tables = {'wasm': [39, 37], 'ir': [40, 38]}
rows = []


def read(name):
    base = directory / ('declarations-' + name)
    data = json.loads(base.with_suffix('.json').read_text())
    return base, data


def check_output(row, data):
    assert row['returncode'] == 0, row
    assert row['output'] == data['expected'][row['kind']], row
    assert row['warnings'] == data['expected']['warnings'], row


for mode in ('trial', 'install'):
    install = int(mode == 'install')
    for kind in ('ir', 'wasm'):
        for jobs in (1, 4, 8):
            base, data = read(f'{mode}-{kind}-{jobs}')
            row, = data['rows']
            check_output(row, data)
            assert row['success'] and row['jobs'] == jobs and row['kind'] == kind, row
            assert row['checkpoints'] == [[0, first, install], [1, second, install]], row
            assert row['audits'] == ([] if install else [[n, 0] for n in tables[kind]]), row
            with gzip.open(base.with_suffix('.log.gz'), 'rb') as log:
                trace = log.read()
            for tag in (b'LIVE_FRONTIER_IMPORT 324154 ', b'LIVE_FRONTIER_IMPORT 323879 '):
                assert tag in trace, (base, tag)
            aliases = re.findall(rb'^LIVE_FRONTIER_DECLARE_ALIASED (\d+) (\d+)$', trace, re.M)
            assert {canonical for _, canonical in aliases} == {b'76087', b'76145'}, (base, aliases)
            rows.append(row)

base, mixed = read('mixed')
row, = mixed['rows']
check_output(row, mixed)
assert row['success'] and row['audits'] == [[37, 0]], row
assert row['checkpoints'] == [[0, first, 1], [1, second, 0]], row
rows.append(row)

base, rejected = read('reject')
row, = rejected['rows']
check_output(row, rejected)
assert row['checkpoints'] == [[0, first, 1]], row
with gzip.open(base.with_suffix('.log.gz'), 'rb') as log:
    assert b'LIVE_FRONTIER_ALIAS_REJECT\n' in log.read()

print(json.dumps({
    **{key: mixed[key] for key in ('compiler', 'options', 'expected', 'affinity')},
    'rows': rows,
    'declaration_rejection': {'compiler': rejected['compiler'], 'row': row},
}, indent=2))
