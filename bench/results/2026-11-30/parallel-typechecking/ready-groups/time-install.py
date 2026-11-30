#!/usr/bin/env python3
"""Pair actual inner-boundary installs with the same compiler's cold control."""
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
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'plan', 'output'):
    p.add_argument(name, type=Path)
p.add_argument('--rounds', type=int, default=7)
p.add_argument('--group', action='append', choices=['initOpen', 'complete'])
p.add_argument('--no-proof', action='store_true')
p.add_argument('--brief', action='store_true')
p.add_argument('--shared', action='store_true')
p.add_argument('--verbose-control', action='store_true')
p.add_argument('--launch', type=int)
args = p.parse_args()

groups = {'initOpen': '9721:1038202:1028193', 'complete': '9721:1038347:1037136'}
variants = args.group or list(groups)
if args.launch is not None:
    groups = {key: str(args.launch) + ':' + pair.split(':', 1)[1] for key, pair in groups.items()}
util = runpy.run_path(str(args.utilities))
plans = json.loads(args.plan.read_text())['candidates']
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_',
                            'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}
cmd = ['timeout', '60', args.compiler.resolve(), args.entry.resolve(),
       '--stdlib', args.stdlib.resolve(), '--target', 'wasm-direct',
       '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
       '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
rows = []

with tempfile.TemporaryDirectory(prefix='goose-ready-install-') as temp, \
     gzip.open(args.output.with_suffix('.log.gz'), 'wb') as trace:
    out, phases = Path(temp) / 'out', Path(temp) / 'phases'

    def run(mode, jobs, kind, index):
        e = env.copy()
        if mode != 'ordinary':
            pair = groups[mode.removesuffix('-shared').removesuffix('-verbose')]
            tokens = {1162775, *(r['token'] for r in plans[pair]['selected'])}
            e.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=pair, GOOSE_NATIVE_OWNERSHIP='1',
                     GOOSE_NATIVE_TRACE_DIRECT='1', GOOSE_NATIVE_PUBLICATION='1',
                     GOOSE_NATIVE_GRANULE='4', GOOSE_NATIVE_NODE_MERGE='1', GOOSE_NATIVE_STATE='install',
                     GOOSE_NATIVE_STATE_FAST='1', GOOSE_PEER_CLOSE_AT_DEMAND='1',
                     GOOSE_LEASE_EXCHANGE='ready:' + ','.join(map(str, sorted(tokens))),
                     GOOSE_NATIVE_DECLARATION_ALIASES='1', GOOSE_NATIVE_SCOPE_ALIASES='1',
                     GOOSE_NATIVE_REWRITE_ALIASES='1')
            if args.brief and not mode.endswith('-verbose'):
                e['GOOSE_NATIVE_LOOK_BRIEF'] = '1'
            if mode.endswith('-shared'):
                e['GOOSE_NATIVE_SHARED_APPEND'] = 'wide'
        out.unlink(missing_ok=True)
        phases.unlink(missing_ok=True)
        command = [*cmd, '--jobs', str(jobs)]
        command += ['--wasm-stats', phases, '-o', out] if kind == 'wasm' else ['--dump-ir']
        with (out.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stdout, \
             tempfile.TemporaryFile() as err:
            began = time.perf_counter_ns()
            proc = subprocess.run(command, env=e, stdout=stdout, stderr=err)
            wall = time.perf_counter_ns() - began
            err.seek(0)
            log = err.read()
        lines = log.splitlines(keepends=True)
        ordinary_text = b''.join(line for line in lines if not line.startswith(b'LIVE_'))
        parsed, warnings = util['parse'](ordinary_text)
        output = util['digest'](out) if proc.returncode == 0 else None
        installed = b'LIVE_STATE_INSTALLED\n' in lines
        success = (proc.returncode == 0 and output == util['EXPECTED'][kind] and
                   warnings == util['EXPECTED']['warnings'] and installed == (mode != 'ordinary'))
        row = dict(arm=mode, jobs=jobs, kind=kind, round=index, wall_ns=wall,
                   returncode=proc.returncode, installed=installed, success=success,
                   output=output, warnings=warnings)
        for name in ('packet', 'early_ns', 'serial_ns', 'predecessor_ns',
                     'launch_to_demand_ns', 'worker_ready_minus_demand_ns', 'match_ns', 'alias_ns'):
            if name in parsed:
                row[name] = parsed[name]
        for line in lines:
            if line.startswith(b'LIVE_SHARED_APPEND '):
                row['shared_bytes'], row['partial_page_bytes'] = map(int, line.split()[1:])
        if phases.exists() and proc.returncode == 0:
            stats = json.loads(phases.read_text())
            row.update({k: v for k, v in stats.items() if k.endswith('_ns')})
            row['pure_check_ns'] = stats['typecheck_ns'] - stats['lifetime_ns']
        rows.append(row)
        trace.write(f'RUN {mode} {jobs} {kind} {index}\n'.encode())
        trace.write(b''.join(line for line in lines if not line.startswith((b'LOOK_BODIES', b'LOOK_ORIGINS'))))
        print(mode, jobs, kind, index, f'{wall/1e6:.1f}', success, flush=True)

    arms = ['ordinary', *variants]
    if args.shared:
        arms.extend(name+'-shared' for name in variants)
    if args.verbose_control:
        arms.extend(name+'-verbose' for name in variants)
    for rep in range(args.rounds):
        shift = rep % len(arms)
        for mode in arms[shift:] + arms[:shift]:
            run(mode, 8, 'wasm', rep)
    if not args.no_proof:
        for jobs in (1, 4, 8):
            for mode in arms[1:]:
                run(mode, jobs, 'ir', -1)
                if jobs != 8 or not args.rounds:
                    run(mode, jobs, 'wasm', -1)

summary = {}
reference = {r['round']: r for r in rows if r['arm'] == 'ordinary' and r['success']}
for name in arms[1:]:
    paired = [r for r in rows if r['arm'] == name and r['success'] and r['round'] in reference]
    summary[name] = {'paired': len(paired)}
    for field in ('wall_ns', 'pure_check_ns', 'lifetime_ns'):
        if paired:
            deltas = [(r[field] - reference[r['round']][field])/1e6 for r in paired]
            summary[name][field.removesuffix('_ns')+'_ms'] = statistics.median(deltas)
            summary[name][field.removesuffix('_ns')+'_wins'] = sum(x < 0 for x in deltas)
args.output.write_text(json.dumps(dict(
    compiler=util['digest'](args.compiler), commands=list(map(str, cmd)),
    groups=groups, brief=args.brief,
    affinity=sorted(os.sched_getaffinity(0)), expected=util['EXPECTED'], rows=rows, summary=summary),
    indent=2) + '\n')
