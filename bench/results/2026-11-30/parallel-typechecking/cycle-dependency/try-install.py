#!/usr/bin/env python3
"""Probe whether the grouped large worker result can enter the native installer."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'output'):
    p.add_argument(name, type=Path)
p.add_argument('plans', nargs='+', type=Path)
p.add_argument('--anchors', action='store_true')
args = p.parse_args()
util = runpy.run_path(str(args.utilities))
env = {k: v for k, v in os.environ.items() if not k.startswith(
    ('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_', 'GOOSE_PEER_'))}
common = ['timeout', '35', args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
          '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
          '--reachable-program', '--expansion-node-limit', '1000000', '-O0', '--jobs', '8']
rows = []
with tempfile.TemporaryDirectory(prefix='goose-cycle-install-') as tmp:
    wasm = Path(tmp) / 'blot.wasm'
    for plan in args.plans:
        data = json.loads(plan.read_text())
        for pair, group in data['candidates'].items():
            tokens = {1162775, *(row['token'] for row in group['selected'])}
            e = dict(env, GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=pair, GOOSE_NATIVE_OWNERSHIP='1',
                     GOOSE_NATIVE_TRACE_DIRECT='1', GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4',
                     GOOSE_NATIVE_NODE_MERGE='1', GOOSE_NATIVE_STATE='trial',
                     GOOSE_NATIVE_STATE_FAST='1', GOOSE_PEER_CLOSE_AT_DEMAND='1',
                     GOOSE_LEASE_EXCHANGE='ready:' + ','.join(map(str, sorted(tokens))))
            if args.anchors:
                e['GOOSE_NATIVE_NODE_ANCHORS'] = '1'
            run = subprocess.run([*common, '-o', wasm], stderr=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, env=e)
            lines = run.stderr.splitlines(keepends=True)
            tags = (b'LIVE_', b'NATIVE_PACKET ', b'NATIVE_WORKER_', b'NATIVE_OWNERSHIP ', b'NATIVE_PUBLICATION_ERROR')
            trace = [line.decode().rstrip() for line in lines if line.startswith(tags) or b'Assertion' in line]
            result = dict(plan=plan.name, pair=pair, returncode=run.returncode, trace=trace)
            if run.returncode == 0:
                _, warnings = util['parse'](b''.join(line for line in lines if not line.startswith(b'LIVE_')))
                result.update(wasm=util['digest'](wasm), warnings=warnings)
            rows.append(result)
            print(plan.name, pair, run.returncode, trace[-1] if trace else '', flush=True)
args.output.write_text(json.dumps(dict(compiler=util['digest'](args.compiler), rows=rows), indent=2) + '\n')
