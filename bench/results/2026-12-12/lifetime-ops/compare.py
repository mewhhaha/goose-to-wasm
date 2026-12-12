"""Rebuild one frozen compiler with the stock compiler and discovery replay."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'stage-speed'))
from measure import FLAGS, PIN, ROOT, SHA, build, digest, trial

BASE = 'e2f94310a4b0ef549cd4fb147383d7ca76588717'


def unpack(tree, commit):
    tree.mkdir(parents=True)
    with subprocess.Popen(['git', 'archive', commit, 'selfhost/*.goose', 'native', 'stdlib'],
                          stdout=subprocess.PIPE, cwd=ROOT) as stream:
        subprocess.run(['tar', 'xf', '-'], stdin=stream.stdout, cwd=tree, check=True)
        if stream.wait():
            raise RuntimeError('git archive failed')


def prepare(d, native):
    unpack(d / 'frozen', PIN)
    unpack(d / 'base', BASE)
    shutil.copytree(d / 'base', d / 'slim')
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', HERE / 'slim.patch'],
                   cwd=d / 'slim', check=True)
    for name in ('frozen', 'base', 'slim'):
        source = d / name
        subprocess.run([native, *FLAGS, '-o', d / f'{name}.wasm'], cwd=source, check=True)
        if name != 'frozen':
            for mode in ('worker', 'v8'):
                build(native, d / f'{name}-{mode}.wasm', mode == 'v8', source=source)


def compare(d, runner, baseline, candidate, modes, rounds):
    if digest(d / 'frozen.wasm') != SHA:
        raise RuntimeError('Unexpected reference output')
    ref = (d / 'frozen.wasm').read_bytes()
    hosts = [runner, '--memory-limit-mib', '262144', '--threads', '8']
    programs = {}
    for name, native in [('base', baseline), ('slim', candidate)]:
        guest = d / f'{name}.wasm'
        programs[name] = {
            'serial': (hosts + [guest, '--'], 1, False),
            'worker': (hosts + [d / f'{name}-worker.wasm', '--'], 2, True),
            'v8': (['node', ROOT / 'scripts/run_wasm.mjs', '--threads', '8',
                    d / f'{name}-v8.wasm', '--'], 2, True),
            'native': ([native], 8, False),
            'prepared': (hosts + ['--cache', d / f'{name}.aot', guest, '--'], 1, False),
        }
        if 'prepared' in modes:
            trial(*programs[name]['prepared'], d, d / 'frozen', ref)
    rows = []
    results = {'compiler': BASE, 'source': PIN, 'sha256': {
        'runner': digest(runner), 'baseline': digest(baseline), 'candidate': digest(candidate),
        **{p.name: digest(p) for p in sorted(d.glob('*.wasm')) if p.name != 'result.wasm'}
    }, 'pairs': rows}
    for i in range(rounds):
        names = ['base', 'slim'] if i % 2 == 0 else ['slim', 'base']
        for mode in modes[i % len(modes):] + modes[:i % len(modes)]:
            pair = {'round': i + 1, 'mode': mode}
            for name in names:
                r = trial(*programs[name][mode], d, d / 'frozen', ref)
                pair[name] = r
                print(i + 1, mode, name, round(r['wall'], 4), r['instructions'], flush=True)
            rows.append(pair)
            (d / 'results.json').write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    os.environ['GOOSEW_DAEMON'] = '0'
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('directory', 'baseline', 'candidate', 'runner'):
        cli.add_argument(name, type=lambda s: Path(s).resolve())
    cli.add_argument('--pairs', type=int, default=6)
    cli.add_argument('--modes', nargs='+', default=['serial', 'worker', 'v8', 'native', 'prepared'])
    cli.add_argument('--step', choices=['prepare', 'time', 'all'], default='all')
    args = cli.parse_args()
    if args.step != 'time':
        prepare(args.directory, args.baseline)
    if args.step != 'prepare':
        compare(args.directory, args.runner, args.baseline, args.candidate, args.modes, args.pairs)
