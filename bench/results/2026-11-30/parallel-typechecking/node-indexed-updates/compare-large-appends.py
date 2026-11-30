#!/usr/bin/env python3
"""Pair packet timings at the larger closure's current merge boundary."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import tempfile

cli = argparse.ArgumentParser(description=__doc__)
for name in ('runner', 'compiler', 'entry', 'stdlib', 'utilities', 'plan', 'output'):
    cli.add_argument(name, type=Path)
cli.add_argument('--rounds', type=int, default=5)
args = cli.parse_args()

rows = []
with tempfile.TemporaryDirectory(prefix='goose-large-appends-') as name:
    temp = Path(name) / 'trial.json'
    base = ['python3', args.runner, args.compiler, args.entry, args.stdlib, args.utilities,
            temp, args.plan, '--declarations', '--scopes', '--details',
            '--only', '10092:10311:1038700']
    for rep in range(args.rounds):
        order = ('copied', 'shared') if rep % 2 == 0 else ('shared', 'copied')
        for mode in order:
            extra = ['--shared', 'wide'] if mode == 'shared' else []
            subprocess.run([*base, *extra], check=True)
            trial = json.loads(temp.read_text())
            row, = trial['rows']
            stats, = [line.split()[1:] for line in row['trace'] if line.startswith('NATIVE_PACKET ')]
            packet, pages, faults, changed, launch, protection, worker, pack, late = map(int, stats)
            shared = tail = 0
            if mode == 'shared':
                report, = [line for line in row['trace'] if line.startswith('LIVE_SHARED_APPEND ')]
                shared, tail = map(int, report.split()[1:])
                assert shared > 0
            conflict, = [line for line in row['trace'] if line.startswith('LIVE_NODE_CONFLICT ')]
            rows.append(dict(rep=rep, mode=mode, status=row['returncode'], conflict=conflict,
                             packet_bytes=packet, shared_bytes=shared, tail_bytes=tail,
                             logical_bytes=packet + shared, saved_pages=pages, faults=faults,
                             changed_rows=changed, protection_ns=protection, worker_ns=worker,
                             pack_ns=pack, ready_minus_demand_ns=late, trace=row['trace']))

expect = rows[0]
for r in rows:
    for key in ('status', 'conflict', 'changed_rows', 'logical_bytes'):
        assert r[key] == expect[key], (key, r[key], expect[key])
reference = {r['rep']: r for r in rows if r['mode'] == 'copied'}
shared = [r for r in rows if r['mode'] == 'shared']
fields = ('protection_ns', 'worker_ns', 'pack_ns', 'ready_minus_demand_ns')
medians = {mode: {field: statistics.median(r[field] / 1e6 for r in rows if r['mode'] == mode)
                  for field in fields} for mode in ('copied', 'shared')}
paired = {field: statistics.median((r[field] - reference[r['rep']][field]) / 1e6 for r in shared)
          for field in fields}
args.output.write_text(json.dumps(dict(compiler=trial['compiler'], rows=rows, medians_ms=medians,
                                       paired_ms=paired), indent=2) + '\n')
