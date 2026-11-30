#!/usr/bin/env python3
"""Measure real native checker installation and audit the frozen Blot2 output."""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time

FIELDS = {
    'NATIVE_DEMAND_SPAN': ('span_ns', 'span_minor_faults', 'span_major_faults', 'span_user_us',
                           'span_sys_us', 'span_voluntary_switches', 'span_involuntary_switches'),
    'NATIVE_SPLIT': ('split_entry_delta_ns',),
    'NATIVE_POPULATE': ('populate_ns', 'populated_pages', 'populated_ranges'),
    'NATIVE_SNAPSHOT': ('original_pages_ns', 'snapshot_reads', 'polled_pages'),
    'LIVE_STATE_MAP': ('mapping_ns', 'edges_ns', 'edges_restored'),
    'LIVE_NODE_PROJECT': ('node_rows', 'node_updates', 'node_appends', 'maps_and_edges_ns',
                          'node_copy_ns', 'node_updates_ns', 'node_appends_ns'),
    'LIVE_STATE_PROJECT': ('table_rows_ns', 'indexes_ns'),
    'LIVE_STATE_VERIFIED': ('tables_exact', 'tables_differing', 'table_compare_ns'),
    'LIVE_NODE_VERIFIED': ('nodes_exact', 'node_compare_ns'),
}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('compiler', 'entry', 'stdlib', 'utilities', 'output'):
        cli.add_argument(arg, type=Path)
    cli.add_argument('--rounds', type=int, default=7)
    cli.add_argument('--no-proof', action='store_true')
    cli.add_argument('--phase-stats', action='store_true')
    cli.add_argument('--modes', nargs='+', default=['ordinary', 'serial-span', 'signal', 'soft'])
    cli.add_argument('--proof-mode', action='append', default=[])
    args = cli.parse_args()
    if args.rounds and args.modes[0] != 'ordinary':
        cli.error('timed runs require ordinary as the first reference mode')
    util = runpy.run_path(str(args.utilities))
    expected, windows = util['EXPECTED'], util['WINDOWS']
    flags = ['--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536',
             '--library', '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
    common = ['timeout', '90', args.compiler.resolve(), args.entry.resolve(), '--stdlib',
              args.stdlib.resolve(), *flags]
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
    alias_fingerprints = {}
    result = dict(compiler=util['digest'](args.compiler), flags=list(map(str, common[3:])),
                  cpus=sorted(os.sched_getaffinity(0)), expected=expected, rows=[], load_start=os.getloadavg())
    with tempfile.TemporaryDirectory(prefix='goose-live-state-') as work, \
         gzip.open(args.output.with_suffix('.log.gz'), 'wb') as logs:
        output = Path(work) / 'blot'
        stats = Path(work) / 'stats.json'

        def run(mode, window, jobs, kind, rep):
            switches = env.copy()
            if mode != 'ordinary':
                switches.update(GOOSE_DELTA_CALLS='0', GOOSE_NATIVE_MEASURE_SPAN='9603:9854')
            if mode not in ('ordinary', 'serial-span'):
                switches.update(GOOSE_LEASE_LOOKAHEAD=windows[window], GOOSE_NATIVE_OWNERSHIP='1',
                                GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4',
                                GOOSE_NATIVE_NODE_MERGE='1', GOOSE_NATIVE_STATE_FAST='1',
                                GOOSE_NATIVE_TRACE_DIRECT='1',
                                GOOSE_NATIVE_STATE='trial' if mode.startswith('trial') else 'install')
            placement, _, plan = mode.removeprefix('trial-').partition('-')
            if placement in ('worker', 'parent'):
                switches['GOOSE_NATIVE_POPULATE'] = plan
                if placement == 'parent':
                    switches['GOOSE_NATIVE_POPULATE_PARENT'] = '1'
            if placement == 'soft':
                switches['GOOSE_NATIVE_SOFT_DIRTY'] = '1'
            if placement == 'split':
                stage, _, schedule = plan.partition('-')
                switches['GOOSE_NATIVE_SPLIT_PREFIX'] = stage
                if schedule:
                    setting = {'j': 'GOOSE_NATIVE_WORKER_PARSE_JOBS',
                               'c': 'GOOSE_NATIVE_WORKER_CPUS',
                               'n': 'GOOSE_NATIVE_WORKER_NICE'}[schedule[0]]
                    switches[setting] = schedule[1:]
            cmd = [*common, '--jobs', str(jobs)]
            cmd += ['--dump-ir'] if kind == 'ir' else ['-o', output]
            if args.phase_stats and kind == 'wasm':
                stats.unlink(missing_ok=True)
                cmd += ['--wasm-stats', stats]
            with tempfile.TemporaryFile() as stderr, (output.open('wb') if kind == 'ir' else
                                                       open(os.devnull, 'wb')) as stdout:
                start = time.perf_counter_ns()
                proc = subprocess.run(cmd, env=switches, stdout=stdout, stderr=stderr)
                elapsed = time.perf_counter_ns() - start
                stderr.seek(0)
                log = stderr.read()
            assert proc.returncode == 0, log[:3600]
            row = dict(mode=mode, window=window, jobs=jobs, kind=kind, round=rep, wall_ns=elapsed)
            if args.phase_stats and kind == 'wasm':
                phase = json.loads(stats.read_text())
                row.update({name: phase[name] for name in ('parse_ns', 'typecheck_ns', 'lifetime_ns',
                                                            'optimize_ns', 'backend_ns')})
                row['checking_without_lifetime_ns'] = row['typecheck_ns'] - row['lifetime_ns']
                row['parse_and_check_ns'] = row['parse_ns'] + row['checking_without_lifetime_ns']
            remaining = []
            printed = []
            for line in log.splitlines(keepends=True):
                tag, _, rest = line.partition(b' ')
                key = tag.decode()
                if key in FIELDS:
                    row.update(zip(FIELDS[key], map(int, rest.split()), strict=True))
                elif line == b'LIVE_STATE_INSTALLED\n':
                    row['installed'] = True
                elif tag == b'LIVE_STATE_FAST':
                    row['extended_indexes'] = int(rest)
                elif tag != b'LIVE_NODE_ALIASES':
                    remaining.append(line)
                if line.startswith((b'LIVE_', b'NATIVE_OWNERSHIP', b'NATIVE_PACKET', b'NATIVE_DEMAND_SPAN',
                                    b'NATIVE_SNAPSHOT', b'NATIVE_POPULATE', b'NATIVE_SPLIT')):
                    printed.append(line)
            parsed, warnings = util['parse'](b''.join(remaining))
            if placement in ('worker', 'parent'):
                assert row.get('populated_pages', 0) > 0, (mode, jobs, kind)
            if placement == 'split':
                assert 'split_entry_delta_ns' in row, (mode, jobs, kind)
            if mode != 'ordinary':
                assert 'span_ns' in row, (mode, jobs, kind)
            if mode not in ('ordinary', 'serial-span'):
                aliases = parsed['aliases']
                assert len(aliases) == 22 and sum(a[1] for a in aliases) > 0
                fingerprint = sha256(json.dumps(aliases).encode()).hexdigest()
                previous = alias_fingerprints.setdefault(window, fingerprint)
                assert fingerprint == previous, (window, mode, fingerprint, previous)
                row['alias_fingerprint'] = fingerprint
                row['worker_to_demand_ns'] = parsed['worker_ready_minus_demand_ns']
                row['packet_to_demand_ns'] = parsed['packet']['packet_ready_minus_demand_ns']
                packet = parsed['packet']
                row.update({key: packet[key] for key in ('bytes', 'pages', 'faults', 'rows', 'launch_ns',
                                                          'protection_ns', 'worker_ns', 'pack_ns')})
                assert (row['faults'] > 0) != (placement == 'soft'), row
                look = next(line for line in remaining if line.startswith(b'LOOK_EARLY '))
                row['worker_checked_bodies'] = int(look.split()[-2])
            if mode.startswith('trial'):
                assert row['tables_differing'] == 0 and row['nodes_exact'] == row['node_rows']
                look = next(line for line in remaining if line.startswith(b'LOOK_SERIAL '))
                row['ordered_checked_bodies'] = int(look.split()[-2])
                row['ordered_check_ns'] = parsed['serial_ns']
            elif mode not in ('ordinary', 'serial-span'):
                assert row['installed'] and 'serial_ns' not in parsed
            row['output_hash'] = util['digest'](output)
            row['warning_hash'] = warnings
            assert row['output_hash'] == expected[kind], row
            assert warnings == expected['warnings'], row
            result['rows'].append(row)
            logs.write(f'RUN {mode} {window} {jobs} {kind} {rep}\n'.encode())
            logs.write(b''.join(printed))
            print(mode, window, jobs, kind, rep, round(elapsed/1e6, 2),
                  row.get('tables_exact', ''), flush=True)

        arms = [(mode, 'early') for mode in args.modes]
        for rep in range(args.rounds):
            shift = rep % len(arms)
            for mode, window in arms[shift:] + arms[:shift]:
                run(mode, window, 8, 'wasm', rep)
        if not args.no_proof:
            installs = [mode for mode in args.modes if mode not in ('ordinary', 'serial-span')]
            for mode in args.proof_mode or installs:
                run('trial-' + mode, 'early', 8, 'wasm', -1)
                for jobs in (1, 4, 8):
                    if jobs != 8 or not args.rounds or mode not in args.modes:
                        run(mode, 'early', jobs, 'wasm', -1)
                    run(mode, 'early', jobs, 'ir', -1)
    result['load_end'] = os.getloadavg()
    summary = result['median_ms'] = {}
    reference = {r['round']: r for r in result['rows'] if r['mode'] == 'ordinary'}
    tracked = {r['round']: r for r in result['rows'] if r['mode'] == 'signal'}
    for mode, window in arms:
        rows = [r for r in result['rows'] if r['mode'] == mode and r['window'] == window and r['round'] >= 0]
        if not rows:
            continue
        key = mode + '_' + window if mode != 'ordinary' else mode
        summary[key] = {k: statistics.median(r[k]/1e6 for r in rows)
                        for k in rows[0] if k.endswith('_ns')}
        for name in ('span_minor_faults', 'span_major_faults', 'span_user_us', 'span_sys_us',
                     'span_voluntary_switches', 'span_involuntary_switches', 'bytes', 'faults', 'pages', 'rows',
                     'populated_pages', 'populated_ranges'):
            if name in rows[0]:
                summary[key][name] = statistics.median(r[name] for r in rows)
        summary[key]['paired_wall_change'] = statistics.median(
            (r['wall_ns'] - reference[r['round']]['wall_ns'])/1e6 for r in rows)
        for field in ('checking_without_lifetime_ns', 'parse_and_check_ns', 'lifetime_ns'):
            if field in rows[0]:
                summary[key][f'paired_{field}'] = statistics.median(
                    (r[field] - reference[r['round']][field])/1e6 for r in rows)
        if tracked:
            summary[key]['paired_wall_change_vs_signal'] = statistics.median(
                (r['wall_ns'] - tracked[r['round']]['wall_ns'])/1e6 for r in rows)
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
