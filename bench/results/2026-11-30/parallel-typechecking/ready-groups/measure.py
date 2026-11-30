#!/usr/bin/env python3
"""Measure how far ready checker body groups are ahead of ordinary demand."""
import argparse
from collections import defaultdict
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
p.add_argument('--rounds', type=int, default=5)
p.add_argument('--jobs', type=int, default=8)
p.add_argument('--window', action='append')
p.add_argument('--ordinary', action='store_true')
args = p.parse_args()
util = runpy.run_path(str(args.utilities))
adaptive = json.loads(args.plan.read_text())['candidates']['10092:10311:1038700']['selected']
tokens = sorted({1162775, *(row['token'] for row in adaptive)})
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_',
                            'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}


def parse_frames(log):
    frames = [[] for _ in range(3)]
    window = None
    for line in log.splitlines():
        if line.startswith(b'READY_WINDOW '):
            window = tuple(map(int, line.split()[1:]))
        elif line.startswith(b'READY_BODY '):
            side, index, fn, start, end, parent, ready, site, token, *key = map(int, line.split()[1:])
            assert len(frames[side]) == index and parent < index and end >= start
            frames[side].append((fn, start, end, parent, ready, site, token, tuple(key)))
    return window, frames


def analyze(window, frames):
    launch, demand, prefix = window
    worker, predecessor, ordered = frames
    worker_index = defaultdict(list)

    def identity(frame):
        fn, *_, key = frame
        return (-1, fn) if 0 <= fn < prefix else key

    for index, frame in enumerate(worker):
        identity_key = identity(frame)
        if identity_key:
            worker_index[identity_key].append(index)

    result = {}
    for name, side in (('predecessor', predecessor), ('ordered', ordered)):
        candidates = []
        counts = defaultdict(int)
        for frame in side:
            counts[identity(frame)] += 1
        for index, frame in enumerate(side):
            fn, start, end, _, published, site, token, key = frame
            if published:
                assert worker[published - 1][0] == fn
            key = identity(frame)
            hits = worker_index.get(key, ())
            if key and counts[key] == 1 and len(hits) == 1:
                got = hits[0]
                completed = worker[got][2]
                if 0 <= fn < prefix and published:
                    assert published - 1 == got and completed <= start
                candidates.append(dict(index=index, function=fn, worker=worker[got][0],
                                       key=key, site=site, token=token, start=start-launch, end=end-launch,
                                       completed=completed-launch, observed=bool(published)))

        def groups(test, threshold):
            # Body intervals are nested or disjoint. Taking the outermost
            # ready body counts every nested check once.
            groups = []
            until = -1
            for row in candidates:
                if row['start'] < until or not test(row, threshold):
                    continue
                groups.append(row)
                until = row['end']
            return dict(count=len(groups), us=sum(r['end']-r['start'] for r in groups)//1000,
                        largest=sorted(groups, key=lambda r: r['start']-r['end'])[:16])

        def replay(gap, cost, wait):
            # Establish the earlier demand induced by each earlier installation.
            # This uses recorded concurrent times and a hypothetical fixed
            # resume cost. It does not model changed worker CPU contention.
            children = defaultdict(list)
            for i, frame in enumerate(side):
                children[frame[3]].append(i)
            by_index = {r['index']: r for r in candidates if r['observed']}
            def visit(i, time):
                _, original, end, _, _, _, _, _ = side[i]
                row = by_index.get(i)
                # Nonblocking policy installs the outermost eligible group.
                if row and not wait and row['completed'] + gap <= time - launch and end-original > cost:
                    return time + cost, [row]
                cursor = original
                finish = time
                choices = []
                for j in children[i]:
                    _, begin, last, *_ = side[j]
                    finish, extra = visit(j, finish + begin - cursor)
                    choices.extend(extra)
                    cursor = last
                finish += end - cursor
                # Optimistic bound that can choose to wait for a known result,
                # trading the wait plus resume cost against its children.
                if row and wait:
                    alternative = max(time, row['completed'] + launch + gap) + cost
                    if alternative < finish:
                        return alternative, [row]
                return finish, choices

            saved = 0
            chosen = []
            for i in children[-1]:
                _, start, end, *_ = side[i]
                finish, rows = visit(i, start-saved)
                saved = end-finish
                chosen.extend(rows)
            return dict(ns=saved, count=len(chosen), largest=sorted(
                chosen, key=lambda r: r['start']-r['end'])[:12])

        ready_modes = {
            'online': (lambda r, gap: r['observed'] and r['start']-r['completed'] >= gap),
            'keyed': (lambda r, gap: r['start']-r['completed'] >= gap),
        }
        result[name] = dict(bodies=len(side), matched=len(candidates),
                            observed=sum(c['observed'] for c in candidates),
                            start_ns=side[0][1]-launch if side else None,
                            end_ns=side[0][2]-launch if side else None,
                            groups={k: {str(gap): groups(test, gap) for gap in (0, 100_000, 1_000_000, 5_000_000)}
                                    for k, test in ready_modes.items()},
                            replay={label: {str(cost): replay(100_000, cost, wait)
                                            for cost in (0, 100_000, 1_000_000, 5_000_000)}
                                    for label, wait in [('ready', False), ('wait', True)]},
                            candidates=candidates)
    return dict(launch_to_demand=demand-launch, worker_bodies=len(worker),
                worker_end=worker[0][2]-launch if worker else None, **result)


windows = args.window or ['10092:10311:1038700', '9854:10311:1038700', '9721:10311:1038700',
                          '9603:9854:660668']
rows = []
command = ['timeout', '75', args.compiler.resolve(), args.entry.resolve(),
           '--stdlib', args.stdlib.resolve(), '--target', 'wasm-direct', '--wasm-memory64',
           '--wasm-max-pages', '65536', '--library', '--reachable-program',
           '--expansion-node-limit', '1000000', '-O0', '--jobs', str(args.jobs)]

with tempfile.TemporaryDirectory(prefix='goose-ready-stream-') as tmp, \
     gzip.open(args.output.with_suffix('.log.gz'), 'wb') as trace:
    out = Path(tmp) / 'output'

    def run(window, mode, kind, rep):
        e = env.copy()
        if mode != 'ordinary':
            e.update(GOOSE_DELTA_CALLS='0', GOOSE_CHECK_READY_TRACE=mode, GOOSE_LEASE_LOOKAHEAD=window)
            if mode == 'stream' and not window.endswith(':660668'):
                e.update(GOOSE_PEER_CLOSE_AT_DEMAND='1',
                         GOOSE_LEASE_EXCHANGE='ready:' + ','.join(map(str, tokens)))
        cmd = command + (['--dump-ir'] if kind == 'ir' else ['-o', out])
        with (out.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stdout:
            start = time.perf_counter_ns()
            proc = subprocess.run(cmd, env=e, stdout=stdout, stderr=subprocess.PIPE)
            wall = time.perf_counter_ns() - start
        assert proc.returncode == 0, proc.stderr[-4000:]
        proof = util['digest'](out)
        light_log = b''.join(line for line in proc.stderr.splitlines(keepends=True)
                             if not line.startswith(b'READY_'))
        phases, warnings = util['parse'](light_log)
        assert proof == util['EXPECTED'][kind] and warnings == util['EXPECTED']['warnings']
        row = dict(window=window, mode=mode, kind=kind, round=rep, wall_ns=wall, output=proof,
                   warnings=warnings, **phases)
        if mode != 'ordinary':
            window_record, frames = parse_frames(proc.stderr)
            row.update(analyze(window_record, frames))
            trace.write(f'RUN {mode} {window} {kind} {rep}\n'.encode())
            trace.write(b''.join(line for line in proc.stderr.splitlines(keepends=True)
                                 if line.startswith((b'READY_', b'LOOK_', b'PEER_'))))
            print(window, mode, kind, rep, f'{wall/1e6:.1f}',
                  'group us', row['predecessor']['groups']['online']['100000']['us'],
                  row['ordered']['groups']['online']['100000']['us'],
                  row['ordered']['groups']['keyed']['100000']['us'],
                  'earlier demand ms', round(row['ordered']['replay']['ready']['1000000']['ns']/1e6, 1),
                  flush=True)
        else:
            print(window, mode, kind, rep, f'{wall/1e6:.1f}', flush=True)
        rows.append(row)

    for window in windows:
        for rep in range(args.rounds):
            arms = ('ordinary', 'serial', 'stream') if args.ordinary else ('serial', 'stream')
            turn = rep % len(arms)
            for mode in arms[turn:] + arms[:turn]:
                run(window, mode, 'wasm', rep)
        run(window, 'stream', 'ir', -1)

summary = {}
for window in windows:
    traces = [r for r in rows if r['window'] == window and r['mode'] == 'stream' and r['kind'] == 'wasm']
    median = statistics.median
    serials = [r for r in rows if r['window'] == window and r['mode'] == 'serial']
    summary[window] = dict(
        serial_snapshot_ms=median(r['serial_ns']/1e6 for r in serials),
        ramp_ms={mode: {cost: median(r['ordered']['replay'][mode][cost]['ns']/1e6 for r in traces)
                        for cost in ('0', '100000', '1000000', '5000000')}
                 for mode in ('ready', 'wait')},
        worker_bodies=median(r['worker_bodies'] for r in traces),
        worker_end_minus_demand_ms=median((r['worker_end']-r['launch_to_demand'])/1e6 for r in traces),
        **{side: {mode: {gap: {'us': median(r[side]['groups'][mode][gap]['us'] for r in traces),
                              'count': median(r[side]['groups'][mode][gap]['count'] for r in traces)}
                          for gap in ('0', '100000', '1000000', '5000000')}
                   for mode in ('online', 'keyed')}
           for side in ('predecessor', 'ordered')},
    )
args.output.write_text(json.dumps(dict(
    compiler=util['digest'](args.compiler), entry=util['digest'](args.entry), jobs=args.jobs,
    plan=util['digest'](args.plan), summary=summary, affinity=sorted(os.sched_getaffinity(0)),
    expected=util['EXPECTED'], rows=rows), separators=(',', ':')) + '\n')
