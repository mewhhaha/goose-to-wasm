#!/usr/bin/env python3
"""Find earlier completed declarations and measure ready-only reuse on Blot2."""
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
for name in ('compiler', 'entry', 'stdlib', 'utilities', 'prefix'):
    p.add_argument(name, type=Path)
p.add_argument('--rounds', type=int, default=5)
p.add_argument('--only-window', action='append')
p.add_argument('--adapt', type=int, default=0)
args = p.parse_args()
util = runpy.run_path(str(args.utilities))
env = {k: v for k, v in os.environ.items()
       if not k.startswith(('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_',
                            'GOOSE_NATIVE_', 'GOOSE_CYCLE_', 'GOOSE_PEER_'))}
cmd = ['timeout', '60', args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
       '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '--library',
       '--reachable-program', '--expansion-node-limit', '1000000', '-O0', '--jobs', '8']
windows = args.only_window or ('10092:10311:1038700', '9854:10311:1038700', '9721:10311:1038700')
solve = 1162775
result = dict(compiler=util['digest'](args.compiler), cpus=sorted(os.sched_getaffinity(0)),
              expected=util['EXPECTED'], rows=[], candidates={})
with tempfile.TemporaryDirectory(prefix='goose-ready-bodies-') as tmp, \
     gzip.open(args.prefix.with_suffix('.log.gz'), 'wb') as traces:
    wasm = Path(tmp) / 'blot.wasm'

    def run(window, tokens, label, index=-1, *, profile=False, packet=False, close_at_demand=True):
        flags = dict(env, GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=window,
                     GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_TRACE_DIRECT='1',
                     GOOSE_LEASE_EXCHANGE='ready:' + ','.join(map(str, sorted(tokens))))
        if profile:
            flags['GOOSE_NATIVE_PROFILE_BODIES'] = '1'
        if packet:
            flags.update(GOOSE_NATIVE_PUBLICATION='1', GOOSE_NATIVE_GRANULE='4')
        if close_at_demand:
            flags['GOOSE_PEER_CLOSE_AT_DEMAND'] = '1'
        with tempfile.TemporaryFile() as err:
            start = time.perf_counter_ns()
            proc = subprocess.run([*cmd, '-o', wasm], env=flags, stdout=subprocess.DEVNULL, stderr=err)
            elapsed = time.perf_counter_ns() - start
            err.seek(0)
            log = err.read()
        assert proc.returncode == 0, log[-2000:]
        # Keep the phase data about the actual worker, even when the coordinator
        # still finishes the ordinary ordered call as the output reference.
        plan, warned = util['parse'](log)
        output = util['digest'](wasm)
        assert output == util['EXPECTED']['wasm'] and warned == util['EXPECTED']['warnings']
        rows = []
        body = defaultdict(list)
        logs = []
        for s in log.splitlines(keepends=True):
            tag, _, extent = s.partition(b' ')
            if tag == b'NATIVE_BODY_FRAME':
                side, *data = extent.split()
                body[side.decode()].append(tuple(map(int, data)))
            elif tag == b'PEER_SLOT':
                token, producer, worker, reason, begun, done, asked, got, applied, reject, a, b = map(int, extent.split())
                rows.append(dict(token=token, producer=producer, worker=worker, reason=reason,
                                 begun=begun, done=done, asked=asked, got=got, applied=applied,
                                 reject=reject, actual=a, expected=b))
            if tag in (b'NATIVE_BODY_FRAME', b'NATIVE_BODY_WINDOW', b'PEER_SLOT', b'LOOK_EARLY',
                       b'LOOK_PREDECESSOR', b'LOOK_SERIAL', b'NATIVE_PACKET') or tag.startswith(b'NATIVE_WORKER'):
                logs.append(s)
        reply = dict(window=window, mode=label, round=index, wall_ns=elapsed, publication=packet,
                     close_at_demand=close_at_demand, peers=rows, output_hash=output, warning_hash=warned)
        for line in logs:
            tag, _, extent = line.partition(b' ')
            if tag in (b'LOOK_EARLY', b'LOOK_PREDECESSOR', b'LOOK_SERIAL'):
                n = list(map(int, extent.split()))
                reply[tag.decode().lower()] = dict(began=n[0], ended=n[1], ns=n[1]-n[0],
                                                   diagnostics=n[-5], frames=n[-2])
        if 'packet' in plan:
            reply['packet'] = plan['packet']
        result['rows'].append(reply)
        traces.write(f'RUN {window} {label} {index}\n'.encode())
        traces.write(b''.join(logs))
        print(window, label, index, reply.get('look_early', {}), sum(r['applied'] >= 0 for r in rows),
              reply.get('packet', {}).get('bytes'), flush=True)
        return body

    def choose(profile, excluded):
        sides = {}
        for side, frames in profile.items():
            by_token = defaultdict(list)
            for fn, token, begin, end, bodies in frames:
                if token >= 0 and bodies:
                    by_token[token].append((fn, begin, end, bodies))
            sides[side] = by_token
        candidates = []
        for tok in sides['P'].keys() & sides['W'].keys():
            if tok == solve or tok in excluded:
                continue
            pub, req = sides['P'][tok], sides['W'][tok]
            if len({row[0] for row in pub + req}) != 1:
                continue
            producer, worker = min(pub, key=lambda row: row[1]), min(req, key=lambda row: row[1])
            if producer[0] in (9208, 1038700) or worker[3] < 4:
                continue
            lead = worker[1] - producer[2]
            if lead < 0:
                continue
            candidates.append(dict(token=tok, node=worker[0], start=worker[1], end=worker[2],
                                   ns=worker[2]-worker[1], bodies=worker[3], ready_ns=lead))
        chosen = []
        for a in sorted(candidates, key=lambda row: (-row['ns'], row['token'])):
            if any(a['start'] < b['end'] and b['start'] < a['end'] for b in chosen):
                continue
            chosen.append(a)
        return chosen[:48], len(candidates)

    for window in windows:
        body = run(window, [solve], 'profile', profile=True)
        excluded = set()
        calibration = []
        for i in range(args.adapt + 1):
            plan, eligible = choose(body, excluded)
            tokens = [solve, *(r['token'] for r in plan)]
            if i == args.adapt:
                break
            run(window, tokens, f'train-{i}')
            rejected = set(row['token'] for row in result['rows'][-1]['peers']
                           if row['applied'] < 0 and row['token'] != solve)
            calibration.append(dict(selected=len(plan), excluded=sorted(rejected)))
            if not rejected:
                break
            excluded.update(rejected)
        result['candidates'][window] = dict(selected=plan, eligible=eligible, calibration=calibration)
        for i in range(args.rounds):
            arms = [('single', [solve]), ('group', tokens)]
            for label, group in arms[i % 2:] + arms[:i % 2]:
                run(window, group, label, i)
        run(window, [solve], 'single-packet', packet=True)
        run(window, tokens, 'group-packet', packet=True)
        if window != windows[0]:
            run(window, [solve], 'premature-close', close_at_demand=False)

result['summary'] = {}
for w in windows:
    pair = {}
    for r in result['rows']:
        if r['window'] == w and r['round'] >= 0:
            pair.setdefault(r['round'], {})[r['mode']] = r
    records = result['summary'][w] = {}
    for label in ('single', 'group'):
        a = [r[label] for r in pair.values()]
        records[label] = dict(
            worker_ms=statistics.median(r['look_early']['ns']/1e6 for r in a),
            checks=statistics.median(r['look_early']['frames'] for r in a),
            diagnostics=max(r['look_early']['diagnostics'] for r in a),
            applied=statistics.median(sum(p['applied'] >= 0 for p in r['peers']) for r in a),
        )
    records['paired_worker_ms'] = statistics.median(
        (r['group']['look_early']['ns'] - r['single']['look_early']['ns'])/1e6 for r in pair.values())
args.prefix.with_suffix('.json').write_text(json.dumps(result, indent=2) + '\n')
