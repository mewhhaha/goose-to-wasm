#!/usr/bin/env python3
"""Verify compiler output while collecting buffered checker traces."""
import argparse
import gzip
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
parser.add_argument('--jobs', type=int, default=8)
parser.add_argument('--kind', choices=('wasm', 'ir'), default='wasm')
parser.add_argument('--rounds', type=int, default=3)
args = parser.parse_args()

reference = dict(wasm='07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa',
                 ir='31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e',
                 warnings='5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, sha256).hexdigest()


flags = [str(args.entry), '--stdlib', str(args.stdlib), '--target', 'wasm-direct', '--wasm-memory64',
         '--wasm-max-pages', '65536', '--library', '--reachable-program', '--expansion-node-limit',
         '1000000', '-O0', '--jobs', str(args.jobs)]
rows = []
with TemporaryDirectory(prefix='goose-check-batches-') as directory, gzip.open(args.report.with_suffix('.log.gz'), 'wb') as log:
    output = Path(directory, 'output')
    command = [str(args.compiler.resolve()), *flags, *(['--dump-ir'] if args.kind == 'ir' else ['-o', str(output)])]
    for round_index in range(args.rounds):
        output.unlink(missing_ok=True)
        stats = Path(directory, 'stats')
        stats.unlink(missing_ok=True)
        with (output.open('wb') if args.kind == 'ir' else open(os.devnull, 'wb')) as stream:
            started = perf_counter_ns()
            result = subprocess.run([*command, '--wasm-stats', str(stats)], stdout=stream, stderr=subprocess.PIPE,
                                    stdin=subprocess.DEVNULL, env={**os.environ, 'GOOSE_PROFILE_CHECK_BATCHES': '1'},
                                    timeout=30, check=False)
            elapsed = perf_counter_ns() - started
        body_lines = [line for line in result.stderr.splitlines(keepends=True) if line.startswith(b'LIVE_CHECK_BATCH_BODY ')]
        warnings = b''.join(line for line in result.stderr.splitlines(keepends=True) if not line.startswith(b'LIVE_CHECK_BATCH_BODY '))
        output_hash = digest(output) if output.is_file() else None
        warning_hash = sha256(warnings).hexdigest()
        match = result.returncode == 0 and output_hash == reference[args.kind] and warning_hash == reference['warnings']
        phases = {name: value for name, value in json.loads(stats.read_text()).items() if name.endswith('_ns')} if stats.exists() else {}
        rows.append(dict(round=round_index, cold_ns=elapsed, exit=result.returncode, bodies=len(body_lines),
                         output=output_hash, warnings=warning_hash, match=match, phases=phases))
        log.write(f'RUN {round_index}\n'.encode() + result.stderr)
        print(round_index, match, len(body_lines), flush=True)
args.report.write_text(json.dumps(dict(compiler=digest(args.compiler), command=flags, reference=reference,
                                       affinity=sorted(os.sched_getaffinity(0)), kind=args.kind, jobs=args.jobs, rows=rows), indent=2)+'\n')
if not all(row['match'] and row['bodies'] for row in rows):
    raise SystemExit(1)
