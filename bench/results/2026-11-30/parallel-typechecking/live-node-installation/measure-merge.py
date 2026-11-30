#!/usr/bin/env python3
"""Compare the live node projection with the ordered checker on frozen Blot2."""
import argparse
from hashlib import file_digest
import gzip
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time

FIELDS = {
    'LIVE_NODE_PROJECT': ('rows', 'mutations', 'appends', 'aliases_ns', 'validation_copy_ns',
                          'prefix_ns', 'append_ns'),
    'LIVE_NODE_VERIFIED': ('verified', 'comparison_ns'),
    'LIVE_NODE_ALIASES': ('builtin_types', 'builtin_symbols', 'interned_types'),
}
TIMING = ('wall_ns', 'aliases_ns', 'validation_copy_ns', 'prefix_ns', 'append_ns', 'merge_ns',
          'comparison_ns', 'serial_ns', 'ready_minus_demand_ns', 'pack_ns')
PHASES = ('parse_ns', 'pure_check_ns', 'lifetime_ns', 'optimize_ns', 'backend_ns')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for file in ('compiler', 'entry', 'stdlib', 'utilities', 'oracle', 'output'):
        cli.add_argument(file, type=Path)
    cli.add_argument('--rounds', type=int, default=5)
    cli.add_argument('--phases', action='store_true')
    cli.add_argument('--early-only', action='store_true')
    args = cli.parse_args()
    modes = ('ordinary', 'shadow', 'packet', 'project') if args.phases else ('ordinary', 'packet', 'project')
    shared = runpy.run_path(str(args.utilities))
    windows, expected, parse, oracle = (shared[name] for name in ('WINDOWS', 'EXPECTED', 'parse', 'oracle'))
    if args.early_only:
        windows = {'early': windows['early']}
    maps = {window: oracle(args.oracle / (window + '.events')) for window in windows}
    cmd = ['timeout', '75', args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
           '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
           '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
    result = dict(compiler=shared['digest'](args.compiler), flags=list(map(str, cmd[3:])),
                  expected=expected, cpus=sorted(os.sched_getaffinity(0)), load_start=os.getloadavg(), rows=[])
    with tempfile.TemporaryDirectory(prefix='goose-live-node-') as tmp, \
         gzip.open(args.output.with_suffix('.log.gz'), 'wb') as logs:
        output = Path(tmp) / 'blot.wasm'
        timing_file = Path(tmp) / 'compiler.json'
        flags = ['--wasm-stats', timing_file] if args.phases else []

        def run(window, mode, rep, jobs):
            switches = env.copy()
            if mode != 'ordinary':
                switches.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=windows[window])
            if mode in ('packet', 'project'):
                switches.update(GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1',
                                GOOSE_NATIVE_GRANULE='4')
            if mode == 'project':
                switches['GOOSE_NATIVE_NODE_MERGE'] = '1'
            with tempfile.TemporaryFile() as stderr:
                start = time.perf_counter_ns()
                proc = subprocess.run([*cmd, *flags, '--jobs', str(jobs), '-o', output],
                                      env=switches, stdout=subprocess.DEVNULL, stderr=stderr)
                elapsed = time.perf_counter_ns() - start
                stderr.seek(0)
                raw = stderr.read()
            assert proc.returncode == 0, raw[:2500]
            stats = {}
            remaining = []
            for line in raw.splitlines(keepends=True):
                tag, _, values = line.partition(b' ')
                if tag.decode() in FIELDS:
                    stats.update(zip(FIELDS[tag.decode()], map(int, values.split()), strict=True))
                else:
                    remaining.append(line)
            info, warnings = parse(b''.join(remaining))
            if mode == 'shadow':
                stats['serial_ns'] = info['serial_ns']
            if mode in ('packet', 'project'):
                assert all(info[key] == value for key, value in maps[window].items())
                stats.update(pack_ns=info['packet']['pack_ns'], packet_bytes=info['packet']['bytes'],
                             ready_minus_demand_ns=info['packet']['packet_ready_minus_demand_ns'],
                             serial_ns=info['serial_ns'])
            if mode == 'project':
                assert stats['verified'] == stats['rows'] == 1341126
                stats['merge_ns'] = stats['prefix_ns'] + stats['append_ns']
            if args.phases:
                timing = json.loads(timing_file.read_text())
                timing_file.unlink()
                timing['pure_check_ns'] = timing['typecheck_ns'] - timing['lifetime_ns']
                stats.update({phase: timing[phase] for phase in PHASES})
            with output.open('rb') as wasm:
                output_hash = file_digest(wasm, 'sha256').hexdigest()
            assert output_hash == expected['wasm'] and warnings == expected['warnings']
            result['rows'].append(dict(window=window, mode=mode, round=rep, jobs=jobs, wall_ns=elapsed,
                                       wasm=output_hash, warnings=warnings, **stats))
            logs.write(f'RUN {window} {mode} {rep} {jobs}\n'.encode())
            logs.write(b''.join(line for line in raw.splitlines(keepends=True) if line.startswith(
                (b'LIVE_', b'NATIVE_OWNERSHIP', b'NATIVE_PACKET'))))
            print(window, mode, rep, jobs, round(elapsed/1e6, 2), stats, flush=True)

        for rep in range(args.rounds):
            idx = rep % len(modes)
            for window in windows:
                for mode in modes[idx:] + modes[:idx]:
                    run(window, mode, rep, 8)
        for window in windows:
            for jobs in (1, 4):
                run(window, 'project', -1, jobs)
    result['load_end'] = os.getloadavg()
    summary = result['median_ms'] = {}
    for window in windows:
        rows = [r for r in result['rows'] if r['window'] == window and r['round'] >= 0]
        baseline = {r['round']: r['wall_ns'] for r in rows if r['mode'] == 'ordinary'}
        summary[window] = {}
        for mode in modes:
            subset = [r for r in rows if r['mode'] == mode]
            summary[window][mode] = {key: statistics.median(r[key]/1e6 for r in subset)
                                     for key in TIMING + PHASES if key in subset[0]}
            summary[window][mode]['paired_wall_ms'] = statistics.median(
                (r['wall_ns'] - baseline[r['round']])/1e6 for r in subset)
            if args.phases:
                base_phases = {r['round']: r for r in rows if r['mode'] == 'ordinary'}
                summary[window][mode]['paired_phases_ms'] = {
                    phase: statistics.median((r[phase] - base_phases[r['round']][phase])/1e6 for r in subset)
                    for phase in PHASES
                }
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
