#!/usr/bin/env python3
"""Exercise the live installer at every previously profiled Blot2 call pair."""
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

cli = argparse.ArgumentParser(description=__doc__)
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'profiles', 'output'):
    cli.add_argument(name, type=Path)
cli.add_argument('--pair', action='append')
cli.add_argument('--install', action='store_true')
cli.add_argument('--jobs', type=int, default=8)
cli.add_argument('--ir', action='store_true')
cli.add_argument('--anchors', action='store_true')
args = cli.parse_args()
util = runpy.run_path(str(args.utilities))
with gzip.open(args.profiles / 'persistent-checker/lookahead.json.gz', 'rt') as file:
    early = json.load(file)['rows']
with gzip.open(args.profiles / 'larger-sibling/windows.json.gz', 'rt') as file:
    windows = json.load(file)['rows']
cases = list(dict.fromkeys(r['pair'] for r in early if r.get('pair')))
cases.extend(pair for pair in dict.fromkeys(r['mode'] for r in windows if ':' in r['mode']) if pair not in cases)
if args.pair:
    cases = args.pair
base = ['timeout', '25', args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
        '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
        '--reachable-program', '--expansion-node-limit', '1000000', '-O0', '--jobs', '8']
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
data = dict(compiler=util['digest'](args.compiler), cpus=sorted(os.sched_getaffinity(0)),
            expected=util['EXPECTED'], mode='install' if args.install else 'trial', jobs=args.jobs, rows=[])
filter_tag = (b'LIVE_', b'NATIVE_', b'LOOK_UNAVAILABLE', b'LOOK_PREDECESSOR ', b'LOOK_EARLY ',
              b'LOOK_SERIAL ', b'delta')
with tempfile.TemporaryDirectory(prefix='goose-state-cases-') as temp, gzip.open(
        args.output.with_suffix('.log.gz'), 'wb') as raw:
    output = Path(temp) / 'blot.out'
    kind = 'ir' if args.ir else 'wasm'
    for pair in cases:
        if output.exists():
            output.unlink()
        switches = dict(env, GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=pair,
                        GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1',
                        GOOSE_NATIVE_GRANULE='4', GOOSE_NATIVE_NODE_MERGE='1',
                        GOOSE_NATIVE_STATE=data['mode'], GOOSE_NATIVE_STATE_FAST='1',
                        GOOSE_NATIVE_TRACE_DIRECT='1')
        if args.anchors:
            switches['GOOSE_NATIVE_NODE_ANCHORS'] = '1'
        start = time.perf_counter_ns()
        flags = ['--dump-ir'] if args.ir else ['-o', output]
        with tempfile.TemporaryFile() as errors, (output.open('wb') if args.ir else
                                                   open(os.devnull, 'wb')) as stdout:
            p = subprocess.run([*base, *flags], stdout=stdout, stderr=errors, env=switches)
            elapsed = time.perf_counter_ns() - start
            errors.seek(0)
            log = errors.read()
        lines = log.splitlines(keepends=True)
        chosen = [line for line in lines if line.startswith(filter_tag) or b'Assertion' in line]
        raw.write(f'PAIR {pair} {p.returncode}\n'.encode())
        raw.write(b''.join(chosen))
        found = [line.decode(errors='replace').rstrip() for line in chosen
                 if not line.startswith((b'NATIVE_SECTION', b'NATIVE_ALIAS'))]
        row = dict(pair=pair, returncode=p.returncode, wall_ns=elapsed, trace=found)
        if p.returncode == 0:
            parsed, warnings = util['parse'](b''.join(line for line in lines if not line.startswith(b'LIVE_')))
            digest = util['digest'](output)
            row.update({kind: digest, 'warnings': warnings, 'output_matches': digest == util['EXPECTED'][kind],
                        'warnings_match': warnings == util['EXPECTED']['warnings']})
        data['rows'].append(row)
        summary = next((line for line in reversed(found) if 'ERROR' in line or 'Assertion' in line or
                        any(marker in line for marker in ('CONFLICT', 'VERIFIED', 'INSTALLED', 'REJECTED',
                                                          'CONTEXT', 'BUILTIN_TYPE'))), 'unavailable')
        print(pair, p.returncode, round(elapsed/1e6, 1), summary, flush=True)
args.output.write_text(json.dumps(data, indent=2) + '\n')
