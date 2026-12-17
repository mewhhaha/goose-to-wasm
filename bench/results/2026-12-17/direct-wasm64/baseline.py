"""Measure the frozen Direct Wasm64 self-build on Linux x86-64."""
import argparse
import itertools
import json
import os
from pathlib import Path
import platform
import random
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1]
sys.path.insert(0, str(RESULTS / '2026-12-16/throughput'))
from compare import ROOT, build, cpu, digest


def read(path):
    return json.loads(path.read_bytes())


OLD = read(RESULTS / '2026-12-14/v2026.6-4/front.json')
NEW = read(HERE.parent / 'v2026.6-6/front.json')
SOURCE = OLD['source']
VERSIONS = ['v2026.6-4', 'v2026.6-5', 'v2026.6-6']
COMPILERS = dict(zip(VERSIONS, [
    read(RESULTS / '2026-12-14/v2026.6-4/tools.json')['goosew_v2026_6_4']['sha256'],
    NEW['tools']['before'], NEW['tools']['after']], strict=True))
MODULES = {v: next(t['sha256'] for t in source['trials']
                   if t['mode'] == 'direct' and t.get('variant') == variant)
           for v, source, variant in zip(VERSIONS, [OLD, NEW, NEW], [None, 'before', 'after'], strict=True)}
FLAGS = ['selfhost/main.goose', '--stdlib', 'stdlib', '-O2', '--wasm-memory64',
         '--wasm-max-pages', '4194304', '--target', 'wasm-direct', '--jobs', 'auto']
LIMIT = 2.0


def prepare(folder):
    if SOURCE != NEW['source']:
        raise ValueError('Historical measurements use different inputs')
    archive = sp.check_output(['git', 'archive', SOURCE, 'selfhost/*.goose', 'stdlib', 'native'], cwd=ROOT)
    sp.run(['tar', 'xf', '-'], input=archive, cwd=folder, check=True)
    os.chdir(folder)
    os.environ['GOOSEW_DAEMON'] = '0'


def measure(exe, expected, flags=FLAGS):
    out = Path('result.wasm')
    out.unlink(missing_ok=True)
    row = build([exe, *flags, '-o', out])
    if digest(out) != expected:
        raise ValueError(f'Unexpected module from {exe}')
    return row


def quiet():
    start = time.monotonic()
    before = cpu()[1]
    time.sleep(0.35)
    return (cpu()[1] - before) / (time.monotonic() - start) <= LIMIT


def run(args):
    tools = dict(zip(VERSIONS, args.compilers, strict=True))
    if {v: digest(p) for v, p in tools.items()} != COMPILERS:
        raise ValueError('Compiler differs from its release receipt')
    model = next(line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                 if line.startswith('model name'))
    data = dict(source=SOURCE, flags=FLAGS, cpu=model, host=platform.platform(), affinity=sorted(os.sched_getaffinity(0)),
                compiler_sha256=COMPILERS, module_sha256=MODULES, separate_upstream_seconds=OLD['reference']['wall'],
                other_cpus_limit=LIMIT, trials=[])
    for v in VERSIONS:
        measure(tools[v], MODULES[v])
    rng = random.Random(95)
    end = time.monotonic() + args.timeout
    accepted = 0
    for _ in range(2):
        orders = list(itertools.permutations(VERSIONS))
        rng.shuffle(orders)
        for order in orders:
            while True:
                if time.monotonic() >= end:
                    raise SystemExit(f'Only {accepted} qualifying rounds. Keep the partial log and retry when idle.')
                if not quiet():
                    continue
                rows = {v: measure(tools[v], MODULES[v]) for v in order}
                ok = all(row['other_cpus'] <= LIMIT for row in rows.values())
                data['trials'].append(dict(accepted=ok, builds=rows))
                args.output.write_text(json.dumps(data, indent=1) + '\n')
                accepted += int(ok)
                print(accepted, len(data['trials']), [r['other_cpus'] for r in rows.values()], flush=True)
                if ok:
                    break


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compilers', nargs=3, type=Path, help='profiled compilers in Snapshot 93, 94, 95 order')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=600, help='maximum seconds to collect all rounds')
    args = parser.parse_args()
    args.compilers = [p.resolve(strict=True) for p in args.compilers]
    args.output = args.output.resolve()
    if args.output.exists():
        parser.error('Choose a fresh output file')
    with tempfile.TemporaryDirectory() as tmp:
        prepare(tmp)
        run(args)
