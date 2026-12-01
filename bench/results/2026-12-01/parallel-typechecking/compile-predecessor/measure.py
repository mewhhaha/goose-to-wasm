#!/usr/bin/env python3
"""Measure the standalone early Blot2 compile closure on frozen inputs."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler', type=Path)
parser.add_argument('reference', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--rounds', type=int, default=1)
parser.add_argument('--variants', nargs='+',
                    choices=('ordinary', 'unpatched', 'direct', 'wide', 'shards', 'mirror',
                             'indexes', 'mirror-indexes', 'inventory', 'trial', 'trial-mirror',
                             'hold', 'hold-mirror', 'mirror-backed'),
                    default=('ordinary', 'direct'))
parser.add_argument('--plan', type=Path)
parser.add_argument('--arena-plan', type=Path)
parser.add_argument('--profile', action='store_true')
parser.add_argument('--proof', action='store_true')
parser.add_argument('--light-guards', action='store_true')
parser.add_argument('--allow-rejected', action='store_true')
args = parser.parse_args()
assert not any('mirror' in variant for variant in args.variants) or args.plan
assert 'mirror-backed' not in args.variants or args.arena_plan

reference = json.loads(args.reference.read_text())
base = [str(args.compiler.resolve()), *reference['options'][1:]]
environment = {key: value for key, value in os.environ.items() if not key.startswith('GOOSE_')}
worker = dict(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD='9603:9854:660668',
              GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1',
              GOOSE_NATIVE_GRANULE='4', GOOSE_NATIVE_NODE_MERGE='1',
              GOOSE_NATIVE_STATE_FAST='1', GOOSE_NATIVE_TRACE_DIRECT='1',
              GOOSE_NATIVE_LOOK_BRIEF='1', GOOSE_NATIVE_PARALLEL_APPLY='1',
              GOOSE_NATIVE_SPLIT_APPLY='1')


def switches(variant):
    if variant == 'ordinary':
        if args.profile:
            return dict(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD='9603:9854:660668',
                        GOOSE_NATIVE_CHECKPOINT_SPAN='serial')
        return {}
    env = dict(worker, GOOSE_NATIVE_STATE='install')
    if variant != 'unpatched':
        env.update(GOOSE_COMPILE_PREDECESSOR='1', GOOSE_COMPILE_PARALLEL_MAPS='1',
                   GOOSE_NATIVE_EXPANSION_LEDGER='1')
    if args.profile:
        env.update(GOOSE_NATIVE_CHECKPOINT_SPAN='parallel', GOOSE_NATIVE_MERGE_PROFILE='1')
    if variant in ('wide', 'shards', 'indexes') or 'mirror' in variant:
        env.update(GOOSE_NATIVE_SHARED_APPEND='wide', GOOSE_NATIVE_EARLY_OWNERSHIP='1')
    if variant in ('shards', 'indexes') or 'mirror' in variant:
        env.update(GOOSE_NATIVE_COMPLETE_PACK_SHARDS='1', GOOSE_NATIVE_COMPLETE_PACK_VECTOR='1')
    if variant in ('indexes', 'mirror-indexes', 'trial-mirror', 'mirror-backed'):
        env.update(GOOSE_NATIVE_BODY_INDEX_TAILS='1', GOOSE_NATIVE_BODY_INDEX_BOUNDS='1',
                   GOOSE_NATIVE_BODY_INDEX_ENCODE='1', GOOSE_NATIVE_BODY_PUBLICATION='1')
    if 'mirror' in variant:
        env.update(GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN=str(args.plan.resolve()),
                   GOOSE_NATIVE_WORKER_HYBRID='1', GOOSE_NATIVE_LAUNCH_MIRROR='1',
                   GOOSE_NATIVE_LAUNCH_MIRROR_PAGES='1', GOOSE_NATIVE_SHARD_MIRROR_COPY='1')
        if not args.light_guards:
            env['GOOSE_NATIVE_LAUNCH_MIRROR_GUARDS'] = '1'
    if variant == 'inventory':
        env.update(GOOSE_NATIVE_GRANULE='1', GOOSE_NATIVE_WORKER_ACCESS_PROBE='1',
                   GOOSE_NATIVE_WRITE_INVENTORY='1')
    if variant == 'mirror-backed':
        env.update(GOOSE_NATIVE_LIVE_ARENAS=str(args.arena_plan.resolve()), GOOSE_JOIN_BORROW_SCRATCH='1')
    if variant.startswith('hold'):
        env['GOOSE_COMPILE_HOLD_SNAPSHOT'] = '1'
    if variant.startswith('trial'):
        env['GOOSE_NATIVE_STATE'] = 'trial'
    return env


def cpu_pressure_total():
    for line in Path('/proc/pressure/cpu').read_text().splitlines():
        if line.startswith('some '):
            token = next(field for field in line.split() if field.startswith('total='))
            return int(token.partition('=')[2])
    raise ValueError('CPU pressure counters unavailable')


def run(variant, jobs, kind, index, temporary, trace):
    output = temporary / 'output'
    output.unlink(missing_ok=True)
    stats = temporary / 'stats.json'
    stats.unlink(missing_ok=True)
    cmd = [*base, '--jobs', str(jobs)]
    cmd += ['--dump-ir'] if kind == 'ir' else ['-o', str(output)]
    if args.profile and kind == 'wasm':
        cmd += ['--wasm-stats', str(stats)]
    pressure = cpu_pressure_total()
    start = time.perf_counter_ns()
    result = subprocess.run(cmd, capture_output=True, timeout=90, env=environment | switches(variant))
    wall = time.perf_counter_ns() - start
    trace.write(f'RUN {variant} {jobs} {kind} {index}\n'.encode() + result.stderr)
    lines = result.stderr.splitlines(keepends=True)
    diagnostic = b''.join(line for line in lines if line.startswith(os.fsencode(base[1].split('/compiler-goose/')[0])))
    wasm_or_ir = result.stdout if kind == 'ir' else output.read_bytes() if output.exists() else b''
    digest = hashlib.sha256(wasm_or_ir).hexdigest()
    warnings = hashlib.sha256(diagnostic).hexdigest()
    installed = b'LIVE_STATE_INSTALLED\n' in lines
    ordered = any(line.startswith(b'LOOK_SERIAL ') for line in lines)
    compared = next((list(map(int, line.split()[1:])) for line in lines
                     if line.startswith(b'LIVE_STATE_VERIFIED ')), [])
    ledger = next((list(map(int, line.split()[1:])) for line in lines
                   if line.startswith(b'LIVE_EXPANSION_LEDGER ')), [])
    mode_ok = ((not installed and not ordered) if variant == 'ordinary' else
               (not installed and ordered and len(compared) == 3 and compared[1] == 0)
               if variant.startswith('trial') else installed and not ordered)
    if 'mirror' in variant:
        mode_ok &= any(line.startswith(b'LIVE_HYBRID_COPIED ') for line in lines)
    if variant.startswith('hold'):
        mode_ok = not installed and not ordered and b'LIVE_COMPILE_HELD_SNAPSHOT\n' in lines
    elif variant not in ('ordinary', 'unpatched'):
        mode_ok &= bool(ledger)
    if variant in ('indexes', 'mirror-indexes', 'trial-mirror', 'mirror-backed'):
        mode_ok &= any(line.startswith(b'LIVE_BODY_INDEX_TAIL ') for line in lines)
    if variant == 'mirror-backed':
        mode_ok &= any(line.startswith((b'LIVE_ARENA_PARTIAL ', b'LIVE_ARENA_BORROW ')) for line in lines)
    exact = result.returncode == 0 and digest == reference['expected'][kind] and warnings == reference['expected']['warnings']
    packet = next((list(map(int, line.split()[1:])) for line in lines if line.startswith(b'NATIVE_PACKET ')), [])
    row = dict(arm=variant, jobs=jobs, kind=kind, round=index, wall_ns=wall,
               returncode=result.returncode, exact=exact, success=exact and mode_ok,
               cpu_pressure_us=cpu_pressure_total() - pressure,
               output=digest, warnings=warnings, installed=installed, packet=packet,
               ledger=ledger, compared=compared)
    for line in lines:
        if line.startswith(b'LIVE_CHECKPOINT_SPAN '):
            _, stage, elapsed, user, system, minor = line.split()
            row[stage.decode()] = dict(wall_ns=int(elapsed), user_ns=int(user), system_ns=int(system),
                                       minor_faults=int(minor))
    if stats.is_file() and result.returncode == 0:
        data = json.loads(stats.read_text())
        row['pure_check_ns'] = data['typecheck_ns'] - data['lifetime_ns']
        row['lifetime_ns'] = data['lifetime_ns']
    print(variant, jobs, kind, index, f'{wall / 1e6:.1f}', row['success'], flush=True)
    if not (row['success'] or args.allow_rejected):
        raise SystemExit(f'failed {variant}: {result.stderr[-2400:].decode(errors="replace")}')
    return row


rows = []
result = dict(compiler=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
              options=base, expected=reference['expected'],
              cpus=sorted(os.sched_getaffinity(0)), load_start=os.getloadavg(), rows=rows)
with tempfile.TemporaryDirectory(prefix='goose-compile-predecessor-') as tmp, \
        gzip.open(args.output.with_suffix('.log.gz'), 'wb') as trace:
    temporary = Path(tmp)
    for index in range(args.rounds):
        order = index % len(args.variants)
        for variant in args.variants[order:] + args.variants[:order]:
            rows.append(run(variant, 8, 'wasm', index, temporary, trace))
    if args.proof:
        for jobs in (1, 4, 8):
            for kind in ('wasm', 'ir'):
                for variant in args.variants:
                    rows.append(run(variant, jobs, kind, -1, temporary, trace))
result['load_end'] = os.getloadavg()
args.output.write_text(json.dumps(result, indent=2) + '\n')
