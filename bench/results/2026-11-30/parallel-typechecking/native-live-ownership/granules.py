#!/usr/bin/env python3
"""Measure granularity for the early Blot2 packet handoff."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

from measure import EXPECTED, WINDOWS, digest, oracle, parse

cli = argparse.ArgumentParser(description=__doc__)
for name in ('compiler', 'entry', 'stdlib', 'oracle', 'output'):
    cli.add_argument(name, type=Path)
args = cli.parse_args()
rows = []
modes = ('ordinary', '4', '16', '64')
expected_map = oracle(args.oracle / 'early.events')
env = {k: v for k, v in os.environ.items() if not k.startswith(
    ('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
with tempfile.TemporaryDirectory(prefix='goose-packet-grain-') as name:
    output = Path(name) / 'blot.wasm'
    cmd = ['timeout', '75', args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
           '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
           '--reachable-program', '--expansion-node-limit', '1000000', '--jobs', '8', '-O0', '-o', output]
    for rep in range(len(modes)):
        for mode in modes[rep:] + modes[:rep]:
            switches = env.copy()
            if mode != 'ordinary':
                switches.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=WINDOWS['early'],
                                GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1',
                                GOOSE_NATIVE_GRANULE=mode)
            with tempfile.TemporaryFile() as stderr:
                start = time.perf_counter_ns()
                proc = subprocess.run(cmd, env=switches, stdout=subprocess.DEVNULL, stderr=stderr)
                wall_ns = time.perf_counter_ns() - start
                stderr.seek(0)
                log = stderr.read()
            assert proc.returncode == 0, log[-4000:]
            measured, warnings = parse(log)
            wasm = digest(output)
            assert warnings == EXPECTED['warnings'] and wasm == EXPECTED['wasm']
            if mode != 'ordinary':
                assert all(measured.pop(key) == value for key, value in expected_map.items())
            rows.append(dict(mode=mode, round=rep, wall_ns=wall_ns, wasm=wasm, warnings=warnings, **measured))
            print(rep, mode, round(wall_ns/1e6, 2), measured.get('packet', {}), flush=True)
summary = {}
for mode in modes:
    subset = [r for r in rows if r['mode'] == mode]
    summary[mode] = dict(wall_ms=statistics.median(r['wall_ns']/1e6 for r in subset))
    if mode != 'ordinary':
        for key in subset[0]['packet']:
            values = [r['packet'][key] for r in subset]
            summary[mode][key] = statistics.median(values)
        pairs = {r['round']: r['wall_ns'] for r in rows if r['mode'] == 'ordinary'}
        summary[mode]['paired_wall_ms'] = statistics.median(
            (r['wall_ns'] - pairs[r['round']])/1e6 for r in subset)
        summary[mode]['paired_wall_minus_repeated_check_ms'] = statistics.median(
            (r['wall_ns'] - pairs[r['round']] - r['serial_ns'])/1e6 for r in subset)
args.output.write_text(json.dumps(dict(affinity=sorted(os.sched_getaffinity(0)), compiler=digest(args.compiler),
                                       rows=rows, summary=summary), indent=2) + '\n')
