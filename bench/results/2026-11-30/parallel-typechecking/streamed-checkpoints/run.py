#!/usr/bin/env python3
"""Compare two worker checkpoints with the ordered compiler on frozen Blot2."""
import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time

p = argparse.ArgumentParser(description=__doc__)
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'output'):
    p.add_argument(name, type=Path)
p.add_argument('--rounds', type=int, default=5)
p.add_argument('--launch', type=int, default=663100)
p.add_argument('--no-proof', action='store_true')
p.add_argument('--only', choices=('trial', 'install', 'audit-second'))
p.add_argument('--copied', action='store_true')
p.add_argument('--freeze', action='store_true')
p.add_argument('--compare-freeze', action='store_true')
p.add_argument('--compare-launch', action='append', type=int, default=[])
args = p.parse_args()
assert not (args.copied and (args.freeze or args.compare_freeze))

util = runpy.run_path(str(args.utilities))
options = [str(args.compiler.resolve()), str(args.entry.resolve()),
           '--stdlib', str(args.stdlib.resolve()), '--target', 'wasm-direct',
           '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
           '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_',
                            'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}
worker = dict(GOOSE_DELTA_CALLS='0',
              GOOSE_NATIVE_CHECKPOINT_ROOT='1038700', GOOSE_NATIVE_CHECKPOINT_STREAM='1038347:1037136',
              GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_TRACE_DIRECT='1',
              GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4',
              GOOSE_NATIVE_NODE_MERGE='1', GOOSE_NATIVE_STATE_FAST='1',
              GOOSE_NATIVE_LOOK_BRIEF='1', GOOSE_NATIVE_DECLARATION_ALIASES='1',
              GOOSE_NATIVE_SCOPE_ALIASES='1', GOOSE_NATIVE_REWRITE_ALIASES='1',
              GOOSE_NATIVE_CHECKPOINT_SPAN='parallel')
if not args.copied:
    worker['GOOSE_NATIVE_SHARED_APPEND'] = 'wide'
rows = []

with tempfile.TemporaryDirectory(prefix='goose-checkpoint-stream-') as temp, \
     gzip.open(args.output.with_suffix('.log.gz'), 'wb') as trace:
    out, phases = Path(temp) / 'out', Path(temp) / 'phases'

    def run(mode, jobs, kind, index):
        e = env.copy()
        name, _, other_launch = mode.partition('@')
        launch = int(other_launch) if other_launch else args.launch
        regular = name.removesuffix('-frozen')
        if regular != 'ordinary':
            e.update(worker, GOOSE_NATIVE_STATE='trial' if regular == 'trial' else 'install',
                     GOOSE_LEASE_LOOKAHEAD=f'{launch}:1038202:1028193')
            if args.freeze or name.endswith('-frozen'):
                e['GOOSE_NATIVE_CHECKPOINT_FREEZE'] = '1'
            if regular == 'audit-second':
                e['GOOSE_NATIVE_CHECKPOINT_AUDIT_SECOND'] = '1'
        out.unlink(missing_ok=True)
        phases.unlink(missing_ok=True)
        cmd = ['timeout', '75', *options, '--jobs', str(jobs)]
        cmd += ['--wasm-stats', phases, '-o', out] if kind == 'wasm' else ['--dump-ir']
        with (out.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stdout:
            start = time.perf_counter_ns()
            proc = subprocess.run(cmd, env=e, stdout=stdout, stderr=subprocess.PIPE)
            wall = time.perf_counter_ns() - start
        lines = proc.stderr.splitlines(keepends=True)
        output = util['digest'](out) if proc.returncode == 0 else None
        _, warnings = util['parse'](b''.join(line for line in lines if not line.startswith(b'LIVE_')))
        events = [tuple(map(int, line.split()[1:]))
                  for line in lines if line.startswith(b'LIVE_STREAM_ACCEPT ')]
        audits = [tuple(map(int, line.split()[1:3]))
                  for line in lines if line.startswith(b'LIVE_STATE_VERIFIED ')]
        packets = [tuple(map(int, line.split()[1:]))
                   for line in lines if line.startswith(b'NATIVE_PACKET ')]
        wanted = {'ordinary': [], 'trial': [(0, 1028193, 0), (1, 1037136, 0)],
                  'install': [(0, 1028193, 1), (1, 1037136, 1)],
                  'audit-second': [(0, 1028193, 1), (1, 1037136, 0)]}[regular]
        success = (proc.returncode == 0 and output == util['EXPECTED'][kind] and
                   warnings == util['EXPECTED']['warnings'] and events == wanted and
                   len(audits) == sum(not e[2] for e in wanted) and all(n == 0 for _, n in audits))
        frozen = [tuple(map(int, line.split()[1:]))
                  for line in lines if line.startswith(b'LIVE_STREAM_FROZEN ')]
        shared = [tuple(map(int, line.split()[1:]))
                  for line in lines if line.startswith(b'LIVE_SHARED_APPEND ')]
        row = dict(arm=mode, jobs=jobs, kind=kind, round=index, wall_ns=wall,
                   returncode=proc.returncode, success=success, output=output, warnings=warnings,
                   checkpoints=events, audits=audits, packets=packets, frozen=frozen, shared=shared)
        if phases.exists() and proc.returncode == 0:
            stats = json.loads(phases.read_text())
            row.update({k: v for k, v in stats.items() if k.endswith('_ns')})
            row['pure_check_ns'] = stats['typecheck_ns'] - stats['lifetime_ns']
        rows.append(row)
        trace.write(f'RUN {mode} {jobs} {kind} {index}\n'.encode())
        trace.write(b''.join(lines))
        print(mode, jobs, kind, index, f'{wall/1e6:.1f}', success, events, flush=True)

    modes = ['ordinary', 'install']
    if args.compare_freeze:
        modes.append('install-frozen')
    modes.extend(f'install@{launch}' for launch in args.compare_launch)
    for index in range(args.rounds if args.only is None else 0):
        shift = index % len(modes)
        for mode in modes[shift:] + modes[:shift]:
            run(mode, 8, 'wasm', index)
    if args.only:
        run(args.only, 8, 'wasm', -1)
    elif not args.no_proof:
        run('trial', 8, 'wasm', -1)
        run('audit-second', 8, 'wasm', -1)
        for jobs in (1, 4, 8):
            for kind in ('wasm', 'ir'):
                for mode in modes[1:]:
                    run(mode, jobs, kind, -1)

ordinary = {r['round']: r for r in rows if r['arm'] == 'ordinary' and r['success']}
summary = {}
for mode in modes[1:]:
    paired = [r for r in rows if r['arm'] == mode and r['success'] and r['round'] in ordinary]
    run_stats = summary[mode] = {'paired': len(paired)}
    for field in ('wall_ns', 'pure_check_ns', 'lifetime_ns'):
        if paired:
            ds = [(r[field] - ordinary[r['round']][field])/1e6 for r in paired]
            run_stats[field.removesuffix('_ns') + '_ms'] = statistics.median(ds)
            run_stats[field.removesuffix('_ns') + '_wins'] = sum(x < 0 for x in ds)
args.output.write_text(json.dumps(dict(
    compiler=util['digest'](args.compiler), options=options, launch=args.launch,
    affinity=sorted(os.sched_getaffinity(0)), copied=args.copied, freeze=args.freeze, expected=util['EXPECTED'],
    rows=rows, summary=summary), indent=2) + '\n')
