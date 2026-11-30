#!/usr/bin/env python3
"""Compare the active recursion chain and dependency handoff on frozen Blot2."""
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'output'):
    p.add_argument(name, type=Path)
p.add_argument('--extended', action='store_true')
args = p.parse_args()
util = runpy.run_path(str(args.utilities))
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_',
                            'GOOSE_NATIVE_', 'GOOSE_CYCLE_'))}
common = ['timeout', '30', args.compiler.resolve(), args.entry.resolve(), '--stdlib',
          args.stdlib.resolve(), '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages',
          '65536', '--library', '--reachable-program', '--expansion-node-limit', '1000000',
          '-O0', '--jobs', '8']
rows = []
cases = [('ordinary', None), ('trace', '10092:10311:1038700'),
         ('replay', '10092:10311:1038700'), ('ready', '10092:10311:1038700'),
         ('replay', '9854:10311:1038700')]
if args.extended:
    cases.extend((('replay', '9721:10311:1038700'), ('replay', '9603:10311:1038700')))
with tempfile.TemporaryDirectory(prefix='goose-cycle-') as tmp, \
     gzip.open(args.output.with_suffix('.log.gz'), 'wb') as raw:
    wasm = Path(tmp) / 'blot.wasm'
    for mode, pair in cases:
        e = dict(env, GOOSE_CYCLE_TOKEN='1162775')
        if pair:
            e.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=pair, GOOSE_NATIVE_OWNERSHIP='1',
                     GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4',
                     GOOSE_NATIVE_TRACE_DIRECT='1', GOOSE_LEASE_EXCHANGE=mode+':1162775')
        run = subprocess.run([*common, '-o', wasm], stderr=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, env=e)
        wanted = (b'CYCLE_', b'PEER_SLOT ', b'PEER_DEPENDENCY', b'LOOK_PREDECESSOR ', b'LOOK_EARLY ',
                  b'LOOK_SERIAL ', b'NATIVE_WORKER_', b'NATIVE_PACKET', b'NATIVE_OWNERSHIP ')
        lines = run.stderr.splitlines(keepends=True)
        trace = [l for l in lines if l.startswith(wanted) and b'SECTION' not in l]
        raw.write(f'RUN {mode} {pair}\n'.encode())
        raw.write(b''.join(trace))
        assert run.returncode == 0, run.stderr[-2000:]
        log = b''.join(l for l in lines if not l.startswith(b'CYCLE_'))
        _, warnings = util['parse'](log)
        digest = util['digest'](wasm)
        assert digest == util['EXPECTED']['wasm'] and warnings == util['EXPECTED']['warnings']
        rows.append(dict(mode=mode, pair=pair, wasm=digest, warnings=warnings,
                         trace=[l.decode().rstrip() for l in trace]))
        for line in trace:
            if line.startswith((b'CYCLE_BACKEDGE', b'PEER_SLOT ', b'NATIVE_PACKET ')):
                print(mode, pair, line.decode().rstrip(), flush=True)
args.output.write_text(json.dumps(dict(compiler=util['digest'](args.compiler), rows=rows),
                                  indent=2) + '\n')
