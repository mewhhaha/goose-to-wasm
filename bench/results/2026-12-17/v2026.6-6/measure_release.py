"""Reproduce the Linux Snapshot 94 and 95 comparison from a full checkout."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEC16 = HERE.parents[1] / '2026-12-16'
sys.path.insert(0, str(DEC16 / 'throughput'))
from compare import ROOT, build, digest
from measure import PROGRAMS
from selfbuild import SOURCE, EXPECTED

FLAGS = ['selfhost/main.goose', '--stdlib', 'stdlib', '-O2', '--wasm-memory64',
         '--wasm-max-pages', '4194304']


def write(name, data):
    (HERE / name).write_text(json.dumps(data, indent=1) + '\n')


def frozen(drivers, lib, work):
    previous = json.loads((HERE.parents[1] / '2026-12-14/v2026.6-4/front.json').read_text())
    assert previous['source'] == SOURCE
    archive = sp.check_output(['git', 'archive', SOURCE, 'selfhost/*.goose', 'stdlib', 'native'])
    sp.run(['tar', 'xf', '-'], input=archive, cwd=work, check=True)
    env = os.environ.copy()
    os.environ.update(GOOSEW_WTIME_AOT_LIB=str(lib))
    os.environ.pop('WTIME_AOT_BIN', None)
    data = dict(source=SOURCE, reference=previous['reference'], library=digest(lib),
                tools={k: digest(v) for k, v in drivers.items()}, trials=[])
    try:
        os.chdir(work)
        hashes = {}
        for i in range(-1, 8):
            for mode in (['direct', 'aot'] if i % 2 else ['aot', 'direct']):
                target = 'wasm-direct' if mode == 'direct' else 'aot-x64'
                for key in list(drivers)[::1 if (i // 2) % 2 else -1]:
                    out = work / f'{mode}-{key}'
                    out.unlink(missing_ok=True)
                    row = build([drivers[key], *FLAGS, '--target', target, '--jobs', 'auto', '-o', out])
                    sha = digest(out)
                    if hashes.setdefault(out, sha) != sha:
                        raise ValueError(f'Unstable build of {out}')
                    if i >= 0:
                        data['trials'].append(dict(mode=mode, variant=key, round=i+1,
                                                   bytes=out.stat().st_size, sha256=sha, **row))
        for out in hashes:
            cmd = (['python3', ROOT / 'scripts/run_wasmtime.py', out] if out.name.startswith('direct')
                   else [out, '--allow-files', '.'])
            check = work / 'check.wasm'
            check.unlink(missing_ok=True)
            sp.run([*cmd, '--', *FLAGS, '--jobs', '1', '-o', check.name], check=True)
            if digest(check) != EXPECTED:
                raise ValueError(f'Unexpected rebuild by {out}')
        data['rebuild'] = EXPECTED
        write('front.json', data)
    finally:
        os.chdir(ROOT)
        os.environ.clear()
        os.environ.update(env)


def examples(args, drivers, work):
    ref = json.loads((DEC16 / 'native-c/results.json').read_text())
    tools = dict(**drivers, upstream=args.upstream / 'goose', aot=args.aot, clang=shutil.which('clang'))
    pins = dict(tools={k: digest(v) for k, v in tools.items()}, stdlib=ref['stdlib'], examples={},
                node=sp.check_output(['node', '-v'], text=True).strip())
    for name in PROGRAMS:
        src = ROOT / f'examples/{name}.goose'
        expected = ROOT / f'examples/expected/{name}.out'
        pin = dict(source=digest(src), expected=digest(expected))
        assert all(ref['examples'][name][k] == v for k, v in pin.items())
        for key, compiler in drivers.items():
            out = work / f'{name}.wasm'
            sp.run([compiler, src, '--stdlib', ROOT / 'stdlib', '-O2', '-o', out], check=True)
            assert sp.check_output(['node', ROOT / 'scripts/run_wasm.mjs', out]) == expected.read_bytes()
            pin[key + '_bytes'] = out.stat().st_size
            pin['wasm' if key == 'after' else 'before_wasm'] = digest(out)
        pins['examples'][name] = pin
    write('pins.json', pins)
    for name, flags in [('interleaved', ['--interleave']), ('cache', [])]:
        sp.run([sys.executable, DEC16 / 'native-c/driver.py', '--reference', HERE / 'pins.json',
                *flags, *drivers.values(), args.upstream, args.aot, HERE / f'{name}.json'], check=True)


def clang(compiler, work):
    data = dict(trials=[], units={})
    report = work / 'trial.json'
    for i in range(3):
        for opt in ('0', '2'):
            sp.run([sys.executable, DEC16 / 'native-c/selfbuild.py', compiler, report, '-O', opt], check=True)
            trial = json.loads(report.read_text())
            for k in ('tools', 'cpus', 'source'):
                assert data.setdefault(k, trial[k]) == trial[k]
            level = trial['optimization']
            assert data['units'].setdefault(level, trial['units']) == trial['units']
            data['trials'].extend(dict(**r, round=i+1, optimization=level) for r in trial['trials'])
    write('selfbuild.json', data)


def imports(names):
    return ''.join(f'import {name};\n' for name in names)


def checks(drivers, work):
    modules = [f'mod_{i:05}' for i in range(576)]
    clients = [f'client_{i:05}' for i in range(192)]
    for i, name in enumerate(modules):
        (work / f'{name}.goose').write_text(f'fn func{i}() -> i64 {{ return {i}; }}\n')
    for i, name in enumerate(clients):
        (work / f'{name}.goose').write_text(imports(modules[:64]) + f'fn clientfn{i}() -> i64 {{ return func0(); }}\n')
    fields = ', '.join(f'field_{i}: i64' for i in range(256))
    values = ', '.join(f'field_{i}: {i}' for i in reversed(range(256)))
    arms = ''.join(f'{i} => {i},\n' for i in range(1024))
    cases = {
        'warnings': '//' + 'x'*262141 + '\ndeprecated fn old() {}\nfn main() {\n' + '    old();\n'*2000 + '}\n',
        'match': 'fn dispatch(n: i64) -> i64 { match n {\n' + arms + '_ => -1 } }\nfn main() { print(dispatch(0)); }\n',
        'fields': 'struct S {' + fields + '}\nfn main() { let x = S { ' + values + ' }; print(x.field_0); }\n',
        'imports': imports(modules[64:] + modules[:64] + clients) + 'fn main() { print(clientfn0()); }\n',
    }
    data = {}
    src = work / 'main.goose'
    for name, program in cases.items():
        src.write_text(program)
        jobs = '4' if name == 'imports' else '1'
        flags = [src, '--stdlib', ROOT / 'stdlib', '--check', '--no-daemon', '--error-format=json', '--jobs', jobs]
        diagnostics = [sp.run([v, *flags], check=True, capture_output=True).stderr for v in drivers.values()]
        assert diagnostics[0] == diagnostics[1]
        assert len(json.loads(diagnostics[0] or b'[]')) == (2000 if name == 'warnings' else 0)
        data[name] = dict(source=digest(src), jobs=int(jobs), before=[], after=[])
        for i in range(10):
            for key in list(drivers)[::1 if i % 2 else -1]:
                data[name][key].append(build([drivers[key], *flags]))
    write('checks.json', data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['before', 'after', 'upstream', 'aot', 'lib']:
        parser.add_argument(name, type=lambda s: Path(s).resolve(strict=True))
    parser.add_argument('tasks', nargs='+', choices=['frozen', 'clang', 'checks', 'examples'])
    args = parser.parse_args()
    drivers = dict(before=args.before, after=args.after)
    os.chdir(ROOT)
    os.environ['GOOSEW_DAEMON'] = '0'
    for task in args.tasks:
        print(task, flush=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
            work = Path(temp)
            if task == 'frozen':
                frozen(drivers, args.lib, work)
            elif task == 'clang':
                clang(args.after, work)
            elif task == 'checks':
                checks(drivers, work)
            else:
                examples(args, drivers, work)
