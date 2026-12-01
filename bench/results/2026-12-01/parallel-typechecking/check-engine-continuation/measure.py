#!/usr/bin/env python3
"""Exercise the native continuation against the ordered Blot2 compiler."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler', type=Path)
parser.add_argument('entry', type=Path)
parser.add_argument('stdlib', type=Path)
parser.add_argument('report', type=Path)
parser.add_argument('--mode', action='append', choices=('ordinary', 'whole', 'calls'))
parser.add_argument('--rounds', type=int, default=0)
parser.add_argument('--jobs', type=int, action='append')
parser.add_argument('--kind', action='append', choices=('wasm', 'ir'))
parser.add_argument('--phases', action='store_true')
parser.add_argument('--call', type=int, action='append')
parser.add_argument('--profile-calls', action='store_true')
args = parser.parse_args()
compiler = args.compiler.resolve()
flags = [str(args.entry.resolve()), '--stdlib', str(args.stdlib.resolve()),
         '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536',
         '--library', '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
reference = {
    'wasm': '07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa',
    'ir': '31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e',
    'warnings': '5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd',
}
modes = args.mode or ['ordinary', 'whole', 'calls']
env = os.environ.copy()
for key in list(env):
    if key.startswith(('GOOSE_NATIVE_', 'GOOSE_COMPILE_', 'GOOSE_ORDERED_REPLAY_',
                       'GOOSE_DELTA_', 'GOOSE_RESUME_', 'GOOSE_CHECK_')):
        del env[key]


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, sha256).hexdigest()


def pressure():
    record = Path('/proc/pressure/cpu').read_text().splitlines()[0]
    return int(record.rsplit('total=', 1)[1])


def run(work, mode, jobs, kind, round_no):
    run_env = env.copy()
    if mode != 'ordinary':
        run_env['GOOSE_RESUME_CHECK_ENGINE'] = mode
    if mode == 'calls' and args.call:
        run_env['GOOSE_RESUME_CALLS'] = ','.join(map(str, args.call))
    if args.profile_calls and mode == 'ordinary':
        run_env['GOOSE_RESUME_PROFILE_CALLS'] = '1'
    out = work / 'output'
    stats = work / 'stats.json'
    stats.unlink(missing_ok=True)
    spec = work / 'specializations'
    spec.unlink(missing_ok=True)
    if round_no < 0:
        run_env['GOOSE_RESUME_SPEC_DUMP'] = str(spec)
    command = [str(compiler), *flags, '--jobs', str(jobs)]
    if kind == 'wasm':
        command += ['-o', str(out)]
        if args.phases:
            command += ['--wasm-stats', str(stats)]
    else:
        command += ['--dump-ir']
    p0 = pressure()
    with (out.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stream:
        start = perf_counter_ns()
        process = subprocess.run(command, env=run_env, stdout=stream, stderr=subprocess.PIPE, timeout=30)
        wall = perf_counter_ns() - start
    messages = process.stderr.splitlines(keepends=True)
    warnings = b''.join(line for line in messages if not line.startswith(b'LIVE_ENGINE_'))
    calls = [list(map(int, line.split()[1:])) for line in messages if line.startswith(b'LIVE_ENGINE_CALL ')]
    resumed = [list(map(int, line.split()[1:])) for line in messages if line.startswith(b'LIVE_ENGINE_RESUMED ')]
    output_hash = digest(out) if out.exists() and process.returncode == 0 else None
    warning_hash = sha256(warnings).hexdigest()
    result = dict(mode=mode, jobs=jobs, kind=kind, round=round_no, wall_ns=wall,
                  cpu_pressure_us=pressure() - p0, exit=process.returncode, output=output_hash,
                  warnings=warning_hash, calls=calls, resumed=resumed,
                  specializations=digest(spec) if spec.exists() else None,
                  match=output_hash == reference[kind] and warning_hash == reference['warnings'])
    if stats.exists():
        phases = {key: value for key, value in json.loads(stats.read_text()).items() if key.endswith('_ns')}
        phases['pure_check_ns'] = phases['typecheck_ns'] - phases['lifetime_ns']
        result['phases'] = phases
    return result, process.stderr


rows = []
with TemporaryDirectory(prefix='goose-resume-check-') as tmp, args.report.with_suffix('.log').open('wb') as log:
    work = Path(tmp)
    runs = []
    for index in range(args.rounds):
        shift = index % len(modes)
        runs.extend((mode, 8, 'wasm', index) for mode in modes[shift:] + modes[:shift])
    if not args.rounds:
        runs.extend((mode, jobs, kind, -1) for jobs in args.jobs or (1, 4, 8)
                    for kind in args.kind or ('wasm', 'ir') for mode in modes)
    for mode, jobs, kind, index in runs:
        result, diagnostics = run(work, mode, jobs, kind, index)
        rows.append(result)
        log.write(f'RUN {mode} {jobs} {kind} {index}\n'.encode() + diagnostics)
        log.flush()
        print(mode, jobs, kind, index, result['match'], result['exit'],
              [call[1] for call in result['calls']], f'{result["wall_ns"]/1e6:.2f} ms', flush=True)
args.report.write_text(json.dumps(dict(compiler=digest(compiler), command=flags, reference=reference,
                                       affinity=sorted(os.sched_getaffinity(0)), rows=rows), indent=2) + '\n')
if not all(row['match'] for row in rows):
    raise SystemExit(1)
if args.call:
    for row in rows:
        wanted = args.call if row['mode'] == 'calls' else []
        if [call[1] for call in row['calls']] != wanted:
            raise SystemExit(f'ordered call sequence changed in {row["mode"]} at jobs={row["jobs"]}')
if not args.rounds:
    specs = {row['specializations'] for row in rows}
    if len(specs) != 1 or None in specs:
        raise SystemExit('specialization or binding rows differ')
