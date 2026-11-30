#!/usr/bin/env python3
"""Compare ordinary and packet-mode checker phases with Linux THP off and default."""
import argparse
import json
import os
from pathlib import Path
import runpy
import statistics
import subprocess
import tempfile
import time

cli = argparse.ArgumentParser(description=__doc__)
for name in ('wrapper', 'compiler', 'entry', 'stdlib', 'utilities', 'output'):
    cli.add_argument(name, type=Path)
args = cli.parse_args()
util = runpy.run_path(str(args.utilities))
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
target = ['--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536',
          '--library', '--reachable-program', '--expansion-node-limit', '1000000', '-O0', '--jobs', '8']
prefix = ['timeout', '75', args.wrapper.resolve()]
compiler = [args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(), *target]
modes = (('default', 'ordinary'), ('default', 'packet'), ('off', 'ordinary'), ('off', 'packet'))
rows = []
with tempfile.TemporaryDirectory(prefix='goose-thp-check-') as work:
    stats, wasm = Path(work) / 'stats.json', Path(work) / 'blot.wasm'
    for rep in range(8):
        shift = rep % len(modes)
        for thp, mode in modes[shift:] + modes[:shift]:
            flags = env.copy()
            if mode == 'packet':
                flags.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=util['WINDOWS']['early'],
                             GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4')
            with tempfile.TemporaryFile() as stderr:
                start = time.perf_counter_ns()
                ret = subprocess.run([*prefix, thp, *compiler, '--wasm-stats', stats, '-o', wasm],
                                     env=flags, stdout=subprocess.DEVNULL, stderr=stderr)
                elapsed = time.perf_counter_ns() - start
                stderr.seek(0)
                log = stderr.read()
            assert ret.returncode == 0, log[:1200]
            trace, warnings = util['parse'](log)
            digest = util['digest'](wasm)
            assert digest == util['EXPECTED']['wasm'] and warnings == util['EXPECTED']['warnings']
            timing = json.loads(stats.read_text())
            row = dict(round=rep, thp=thp, mode=mode, wasm=digest, warnings=warnings, wall_ns=elapsed,
                       check_ns=timing['typecheck_ns'] - timing['lifetime_ns'], lifetime_ns=timing['lifetime_ns'])
            if mode == 'packet':
                row.update(serial_ns=trace['serial_ns'], packet=trace['packet'])
            rows.append(row)
            print(rep, thp, mode, *(round(row[k]/1e6, 2)
                                   for k in ('wall_ns', 'check_ns', 'lifetime_ns')), flush=True)
summary = {}
for thp in ('default', 'off'):
    baseline = {r['round']: r for r in rows if r['thp'] == thp and r['mode'] == 'ordinary'}
    packet = [r for r in rows if r['thp'] == thp and r['mode'] == 'packet']
    phases = ('wall_ns', 'check_ns', 'lifetime_ns')
    summary[thp] = {
        'ordinary_ms': {p: statistics.median(r[p]/1e6 for r in baseline.values()) for p in phases},
        'packet_ms': {p: statistics.median(r[p]/1e6 for r in packet) for p in phases},
        'paired_ms': {p: statistics.median((r[p] - baseline[r['round']][p])/1e6 for r in packet)
                      for p in phases},
        'paired_check_minus_repeated_ms': statistics.median(
            (r['check_ns'] - baseline[r['round']]['check_ns'] - r['serial_ns'])/1e6 for r in packet),
        'packet_lead_ms': -statistics.median(r['packet']['packet_ready_minus_demand_ns']/1e6 for r in packet),
    }
result = dict(compiler=util['digest'](args.compiler), cpus=sorted(os.sched_getaffinity(0)),
              host_policy=Path('/sys/kernel/mm/transparent_hugepage/enabled').read_text().strip(),
              flags=target, summary=summary, rows=rows)
args.output.write_text(json.dumps(result, indent=2) + '\n')
