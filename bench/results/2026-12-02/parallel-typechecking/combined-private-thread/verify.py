#!/usr/bin/env python3
"""Check the frozen Blot2 audits, installations and guarded fallback."""
import gzip
import json
from pathlib import Path
import sys


root = Path(sys.argv[1])
targets = (1028193, 1037136)
tables = {'wasm': (39, 37), 'ir': (40, 38)}


def run(name):
    with gzip.open(root / f'{name}.log.gz', 'rb') as trace:
        log = trace.read().splitlines(keepends=True)
    data = json.loads((root / f'{name}.json').read_text())
    for row in data['rows']:
        assert row['success'] and row['returncode'] == 0, row
        assert row['output'] == data['expected'][row['kind']], row
        assert row['warnings'] == data['expected']['warnings'], row
        assert row['private_thread'], row
    return data, log


rows = []
for mode in ('trial', 'install'):
    installed = mode == 'install'
    for kind in ('ir', 'wasm'):
        for jobs in (1, 4, 8):
            data, log = run(f'thread-{mode}-{kind}-{jobs}')
            row, = data['rows']
            assert row['compile_installed'] and b'LIVE_CHECKOUT_JOIN 0\n' in log, row
            assert not row['compile_audit'], row
            assert row['jobs'] == jobs and row['kind'] == kind, row
            assert row['checkpoints'] == [[i, fn, int(installed)] for i, fn in enumerate(targets)]
            assert row['audits'] == ([] if installed else [[n, 0] for n in tables[kind]])
            rows.append(row)

audit, _ = run('thread-three-audits')
audited, = audit['rows']
assert audited['compile_audit'] == [40, 0]
assert audited['audits'] == [[39, 0], [37, 0]]
assert not audited['compile_installed']

layout, log = run('layout-proof')
assert len(layout['rows']) == 8
assert log.count(b'LIVE_CHECKOUT_JOIN 0\n') == 8
assert sum(line.startswith(b'LIVE_CHECKOUT_DONTFORK ') for line in log) == 8
for row in layout['rows']:
    assert row['compile_installed'] and row['isolate_first'] and row['defer_pair_prime'], row

guard, log = run('thread-guard')
rejected, = guard['rows']
assert b'LIVE_CHECKOUT_REJECTED 96\n' in log
assert not rejected['compile_installed'] and rejected['checkpoints'] == [
    [0, targets[0], 1], [1, targets[1], 1],
]
shards, log = run('shards-proof')
assert len(shards['rows']) == 8 and log.count(b'LIVE_CHECKOUT_PACK_SHARDS\n') == 6
for row in shards['rows']:
    assert row['compile_installed'] and row['thread_shards'], row
failed_shard, log = run('shards-reject')
shard_rejected, = failed_shard['rows']
assert b'LIVE_CHECKOUT_REJECTED 96\n' in log
assert not shard_rejected['compile_installed']
assert shard_rejected['checkpoints'] == rejected['checkpoints']
print(json.dumps({
    'thread_compiler': audit['compiler'],
    'layout_compiler': layout['compiler'],
    'expected': layout['expected'],
    'thread_matrix': rows,
    'three_audits': audited,
    'layout_matrix': layout['rows'],
    'checkout_rejection': rejected,
    'shards_compiler': shards['compiler'],
    'shards_matrix': shards['rows'],
    'shard_guard_compiler': failed_shard['compiler'],
    'shard_rejection': shard_rejected,
}, indent=2))
