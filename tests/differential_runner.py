#!/usr/bin/env python3
"""Compare frozen or generated programs with upstream Goose v2026.6."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
from itertools import combinations, islice
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.differential.matrix import CONFIGS, FAILURES, ROOT, matrix, tools
from tests.differential.reduce import exception_key, reduce_case, signature

HERE = Path(__file__).parent
HARVEST = ROOT / 'tests/fixtures/contracts/upstream-differential/harvest'


def baseline():
    cases = {}
    for row in json.loads((ROOT / 'tests/conformance/cases.json').read_text())['cases']:
        if not row['id'].startswith('corpus/contracts/upstream-differential/harvest/'):
            continue
        name = '/'.join(row['id'].split('/')[-3:-1])
        if name not in cases:
            cases[name] = dict(id=name, family=name.split('/')[0], source=(ROOT / row['source']).read_text(),
                               stdin=row.get('stdin', ''), historical={}, pages={})
        cases[name]['historical'][row['target']] = dict(phase=row['phase'], **row['expect'])
        cases[name]['pages'][row['target']] = row.get('maximum_pages')
    return list(cases.values())


def observable(row):
    return tuple(row[k] for k in ('phase', 'exit', 'stdout', 'trap', 'warnings'))


def differences(case, rows):
    issues = []
    first = rows[0]
    for row in rows:
        key = row['config']
        phase = row['phase']
        if phase in FAILURES:
            issues.append(f'{key}:{phase}')
            continue
        if phase != first['phase']:
            issues.append(f'{key}:phase')
        elif phase == 'run':
            for field in ('stdout', 'exit', 'trap'):
                if row[field] != first[field]:
                    issues.append(f'{key}:{field}')
        if row['warnings'] != first['warnings']:
            issues.append(f'{key}:warnings')
        if 'expected_stdout' in case and row['stdout'] != case['expected_stdout']:
            issues.append(f'{key}:control')
        if 'intent' in case:
            actual = phase
            if row['trap']:
                actual = 'trap'
            elif phase == 'run' and row['exit']:
                actual = 'unexpected-exit'
            if actual != case['intent']:
                issues.append(f'{key}:intent')
        if 'historical' in case and not key.startswith('upstream'):
            target = 'native'
            if key.startswith('wasm'):
                target = 'wasm-direct'
            old = case['historical'][target]
            required = list(old.get('stderr_contains', []))
            if 'diagnostic_contains' in old:
                required.append(old['diagnostic_contains'])
            if any(text.lower() not in row['steps'][-1]['stderr'].lower() for text in required):
                issues.append(f'{key}:historical-diagnostic')
            if phase != old['phase']:
                issues.append(f'{key}:historical-phase')
            elif phase == 'run':
                stdout = row['stdout'].encode(errors='surrogateescape').decode(errors='replace')
                if (stdout, row['exit']) != (old['stdout'], old['exit']):
                    issues.append(f'{key}:historical-output')
    return issues


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n')


def cases_for(args):
    if args.command == 'baseline':
        return baseline()
    if args.command == 'expand':
        from tests.differential.interactions import expanded
        return expanded(args.seed)
    if args.command == 'generate':
        from tests.differential.generate import generate
        return generate(args.count, args.seed)
    if args.command in ('replay', 'reduce'):
        if not args.run:
            raise ValueError('Pass --run with a saved run directory')
        manifest = args.run / 'manifest.jsonl'
        meta = json.loads((args.run / 'run.json').read_text())
        if hashlib.sha256(manifest.read_bytes()).hexdigest() != meta['manifest_sha256']:
            raise ValueError('Saved manifest has changed')
        with manifest.open() as stream:
            return [json.loads(line) for line in stream]


def command(args, name):
    return shlex.join(['python3', 'tests/differential_runner.py', 'replay', '--run', str(args.output),
                       '--filter', name, '--compiler', str(args.compiler), '--upstream', str(args.upstream),
                       '--cc', args.cc, '--host', str(args.host), '--output', 'build/replay-' + name.replace('/', '-')])


def audit(case, rows, issues, decisions):
    old = decisions.get(case['id'])
    if old and old['fingerprint'] == exception_key(case, rows) and old['issues'] == issues:
        return old
    return None


def execute(args):
    files, meta = tools(args)
    cases = cases_for(args)
    if args.shards > 1:
        cases = cases[args.shard::args.shards]
    if args.filter:
        selected = {c['id'] for c in cases if args.filter == c['id']}
        if not selected:
            selected = {c['id'] for c in cases if args.filter in c['id']}
        selected.update(c['equivalent_to'] for c in cases if c['id'] in selected and 'equivalent_to' in c)
        cases = [c for c in cases if c['id'] in selected]
    if not cases:
        raise ValueError('No matching cases')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stable = True
    if args.command == 'reduce':
        if len(cases) != 1:
            raise ValueError('Select a single case with --filter')
        report = reduce_case(cases[0], lambda c: matrix(c, files, args.timeout), differences, args.attempts)
        stable = report['stable']
        save(out / 'reduction.json', report)
        (out / 'original.goose').write_text(cases[0]['source'])
        (out / 'reduced.goose').write_text(report['reduced']['source'])
        cases = [report['reduced']]
    if args.command == 'baseline':
        old = json.loads((HARVEST / 'manifest.json').read_text())
        save(out / 'exclusions.json', dict(reasons=old['reasons'], excluded=old['excluded']))
    with (out / 'manifest.jsonl').open('w') as stream:
        for case in cases:
            stream.write(json.dumps(case, sort_keys=True) + '\n')
    paths = [HERE / 'differential_runner.py', *sorted((HERE / 'differential').glob('*.py'))]
    meta['harness'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    meta.update(head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                command=sys.argv, jobs=args.jobs, manifest='manifest.jsonl',
                manifest_sha256=hashlib.sha256((out / 'manifest.jsonl').read_bytes()).hexdigest())
    save(out / 'run.json', meta)
    start = time.monotonic()
    phases = Counter()
    pairs = {}
    controls = {c['equivalent_to'] for c in cases if 'equivalent_to' in c}
    control_rows = {}
    failures = {}
    groups = {}
    accepted = {}
    decisions = json.loads((HERE / 'differential/decisions.json').read_text())
    features = Counter(tag for c in cases for tag in c.get('tags', []))
    outcomes = Counter()
    summary = dict(programs=len(cases), families=Counter(c['family'] for c in cases),
                   expected=len(cases)*len(CONFIGS), status='incomplete', features=features)
    save(out / 'summary.json', summary)
    def check(case):
        rows = matrix(case, files, args.timeout)
        if [row['config'] for row in rows] != CONFIGS:
            raise ValueError(f"Incomplete or unordered matrix for {case['id']}")
        return rows
    def batches(pool):
        # Bound queued work and memory even when a slow case blocks ordered output.
        source = iter(cases)
        while chunk := list(islice(source, 16 * args.jobs)):
            yield from zip(chunk, pool.map(check, chunk), strict=True)

    with ThreadPoolExecutor(args.jobs) as pool, (out / 'results.jsonl').open('w') as stream:
        for n, (case, rows) in enumerate(batches(pool), 1):
            for row in rows:
                stream.write(json.dumps(row) + '\n')
                phases[row['phase']] += 1
            issues = differences(case, rows)
            if case['id'] in controls:
                control_rows[case['id']] = rows
            if 'equivalent_to' in case:
                original = control_rows[case['equivalent_to']]
                for left, right in zip(original, rows, strict=True):
                    if observable(left) != observable(right):
                        issues.append(right['config'] + ':equivalence')
            for a, b in combinations(sorted(set(case.get('tags', []))), 2):
                counts = pairs.setdefault(f'{a} + {b}', Counter())
                for row in rows:
                    if row['phase'] == 'run':
                        counts['executed'] += 1
                    elif row['phase'].endswith('-error') and row['phase'] not in FAILURES:
                        counts['rejected'] += 1
                    else:
                        counts['skipped_or_failed'] += 1
                    if any(s.startswith(row['config']+':') for s in issues):
                        counts['mismatches'] += 1
            outcomes.update(('trap' if r['trap'] else r['phase']) for r in rows)
            decision = audit(case, rows, issues, decisions)
            name = case['id']
            if decision:
                accepted[name] = decision
            elif issues:
                failures[name] = issues
                groups.setdefault(signature(rows, issues), []).append(name)
                folder = out / 'failures' / hashlib.sha256(name.encode()).hexdigest()[:16]
                folder.mkdir(parents=True)
                save(folder / 'case.json', dict(case=case, rows=rows, issues=issues,
                     fingerprint=exception_key(case, rows), replay=command(args, name)))
            if n % 100 == 0:
                print(f'{n}/{len(cases)} programs, {len(failures)} disagreements', flush=True)
                stream.flush()
    elapsed = time.monotonic() - start
    save(out / 'differences.json', failures)
    save(out / 'feature-pairs.json', pairs)
    save(out / 'groups.json', groups)
    save(out / 'reviewed.json', accepted)
    summary.update(reviewed=len(accepted), signatures=len(groups), outcomes=outcomes)
    summary.update(phases=phases, seconds=round(elapsed, 2), programs_per_second=round(len(cases)/elapsed, 3),
                   results=sum(phases.values()), disagreements=len(failures))
    if stable and summary['results'] == summary['expected'] and not FAILURES.intersection(phases):
        summary['status'] = 'pass'
        if failures:
            summary['status'] = 'disagreement'
    save(out / 'summary.json', summary)
    print(json.dumps(summary))
    if summary['status'] == 'incomplete':
        return 2
    return int(summary['status'] != 'pass')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['baseline', 'replay', 'generate', 'reduce', 'expand'])
    parser.add_argument('--attempts', type=int, default=80)
    parser.add_argument('--run', type=Path)
    parser.add_argument('--count', type=int, default=100)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--compiler', type=Path, default=os.getenv('GOOSE_COMPILER', ROOT / 'build/bin/goosew'))
    parser.add_argument('--upstream', type=Path, default=os.getenv('GOOSE_UPSTREAM', shutil.which('goose') or 'goose'))
    parser.add_argument('--host', type=Path, default=ROOT / 'host/rust/target/release/goose-wasmtime')
    parser.add_argument('--cc', default=os.getenv('CC', 'clang'))
    parser.add_argument('--filter')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=30)
    parser.add_argument('--shards', type=int, default=1)
    parser.add_argument('--shard', type=int, default=0, help='zero-based generation shard')
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    if min(args.timeout, args.jobs, args.count, args.attempts) < 1:
        parser.error('Counts, limits and jobs must be positive')
    if not 0 <= args.shard < args.shards or (args.shards > 1 and args.command != 'generate'):
        parser.error('Use --shard from 0 to --shards minus one, only with generate')
    try:
        return execute(args)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    sys.exit(main())
