#!/usr/bin/env python3
"""Measure live Blot2 lookahead cuts against the ordered checker."""
import argparse
import gzip
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler', type=Path)
parser.add_argument('entry', type=Path)
parser.add_argument('stdlib', type=Path)
parser.add_argument('report', type=Path)
parser.add_argument('--cut', action='append', required=True)
parser.add_argument('--target', type=int, default=226773)
parser.add_argument('--rounds', type=int, default=1)
parser.add_argument('--jobs', type=int, default=8)
parser.add_argument('--kind', default='wasm', choices=('wasm', 'ir'))
parser.add_argument('--trace', action='store_true')
parser.add_argument('--trace-effects', action='store_true')
parser.add_argument('--effects-mode', choices=('record', 'frozen', 'live'))
parser.add_argument('--effects-path', type=Path)
parser.add_argument('--effect-report', action='store_true')
parser.add_argument('--effect-prelude', type=int)
args = parser.parse_args()
compiler = args.compiler.resolve()
flags = [str(args.entry.resolve()), '--stdlib', str(args.stdlib.resolve()),
         '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536',
         '--library', '--reachable-program', '--expansion-node-limit', '1000000', '-O0',
         '--jobs', str(args.jobs)]
reference = {
    'wasm': '07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa',
    'ir': '31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e',
    'warnings': '5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd',
}
env = {key: value for key, value in os.environ.items()
       if not key.startswith(('GOOSE_NATIVE_', 'GOOSE_COMPILE_', 'GOOSE_ORDERED_REPLAY_',
                              'GOOSE_DELTA_', 'GOOSE_RESUME_', 'GOOSE_CHECK_', 'GOOSE_ENGINE_'))}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, sha256).hexdigest()


def pressure():
    record = Path('/proc/pressure/cpu').read_text().splitlines()[0]
    return int(record.rsplit('total=', 1)[1])


def run(output, cut, index):
    output.unlink(missing_ok=True)
    job = env.copy()
    if cut != 'ordinary':
        job['GOOSE_ENGINE_LANE'] = f'{cut}:{args.target}'
        if args.trace or args.trace_effects:
            job['GOOSE_ENGINE_LANE_TRACE'] = '1'
        if args.trace_effects:
            job['GOOSE_ENGINE_TRACE_EFFECTS'] = '1'
        if args.effects_mode:
            job['GOOSE_ENGINE_EFFECT_MODE'] = args.effects_mode
        if args.effects_path:
            job['GOOSE_ENGINE_EFFECT_PATH'] = str(args.effects_path.resolve())
        if args.effect_report:
            job['GOOSE_ENGINE_EFFECT_REPORT'] = '1'
        if args.effect_prelude is not None:
            job['GOOSE_ENGINE_EFFECT_PRELUDE'] = str(args.effect_prelude)
    cmd = [str(compiler), *flags]
    cmd += ['--dump-ir'] if args.kind == 'ir' else ['-o', str(output)]
    start_pressure = pressure()
    with (output.open('wb') if args.kind == 'ir' else open(os.devnull, 'wb')) as stream:
        start = perf_counter_ns()
        process = subprocess.Popen(cmd, env=job, stdout=stream, stderr=subprocess.PIPE,
                                   start_new_session=True)
        try:
            _, stderr = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            _, stderr = process.communicate()
        wall_ns = perf_counter_ns() - start
    messages = stderr.splitlines(keepends=True)
    warnings = b''.join(line for line in messages if not line.startswith(b'LIVE_ENGINE_LANE_'))

    def numbers(tag):
        return [list(map(int, line.split()[1:])) for line in messages if line.startswith(tag)]

    window = numbers(b'LIVE_ENGINE_LANE_WINDOW ')
    worker = numbers(b'LIVE_ENGINE_LANE_EXIT ')
    tapes = numbers(b'LIVE_ENGINE_LANE_TAPE ')
    bases = numbers(b'LIVE_ENGINE_LANE_BASE ')
    output_hash = digest(output) if output.exists() and process.returncode == 0 else None
    warning_hash = sha256(warnings).hexdigest()
    result = dict(cut=cut, round=index, wall_ns=wall_ns,
                  cpu_pressure_us=pressure() - start_pressure, exit=process.returncode,
                  output=output_hash, warnings=warning_hash, bases=bases, window=window,
                  worker=worker, tapes=tapes,
                  match=output_hash == reference[args.kind] and warning_hash == reference['warnings'])
    return result, stderr


rows = []
modes = ['ordinary', *args.cut]
with TemporaryDirectory(prefix='goose-engine-lane-') as tmp, gzip.open(args.report.with_suffix('.log.gz'), 'wb') as log:
    output = Path(tmp, 'output')
    for index in range(args.rounds):
        shift = index % len(modes)
        for cut in modes[shift:] + modes[:shift]:
            row, stderr = run(output, cut, index)
            log.write(f'RUN {cut} {index}\n'.encode() + stderr)
            log.flush()
            rows.append(row)
            result = 'matched' if row['match'] else 'mismatch'
            if row['window'] and len(row['tapes']) == 2:
                launch, _, demand, returned = row['window'][0]
                worker = row['tapes'][1]
                late = (worker[2] - demand) / 1e6 if worker[2] else None
                print(cut, index, result, f'lead {(demand-launch)/1e6:.2f} ms',
                      f'worker relative to demand {late}', f'worker exit {row["worker"]}',
                      f'worker diagnostics {worker[6:8]}', flush=True)
            else:
                print(cut, index, result, f'worker exit {row["worker"]}', flush=True)
args.report.write_text(json.dumps(dict(compiler=digest(compiler), command=flags, reference=reference,
                                       affinity=sorted(os.sched_getaffinity(0)), target=args.target,
                                       jobs=args.jobs, kind=args.kind, trace=args.trace,
                                       trace_effects=args.trace_effects, effects_mode=args.effects_mode,
                                       effect_prelude=args.effect_prelude, rows=rows),
                                  indent=2) + '\n')
if not all(row['match'] for row in rows):
    raise SystemExit(1)
