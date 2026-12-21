"""Run each compiler, linker and program in a separate, bounded process."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from tests.conformance import ROOT, digest, native_compile_command

TARGETS = ('upstream', 'native', 'wasm32', 'wasm64')
CONFIGS = [f'{target}-O{level}' for target in TARGETS for level in (0, 2)]
LIMITS = ['--core=0', '--as=2199023255552', '--fsize=16777216']
OUTPUT = 8 * 1024 * 1024
FAILURES = {'timeout', 'output-limit', 'tool-error', 'crash', 'emit-error', 'skip'}


def identity(path):
    if path.is_file():
        return digest(path)
    files = sorted(path.rglob('*.goose'))
    if not files:
        raise ValueError(f'No Goose sources in {path}')
    return hashlib.sha256(json.dumps([(str(p.relative_to(path)), digest(p)) for p in files]).encode()).hexdigest()


def tools(args):
    cc = shutil.which(args.cc)
    if not cc or not shutil.which('prlimit'):
        raise ValueError('Need a C compiler and Linux prlimit')
    files = dict(upstream=args.upstream.resolve(), compiler=args.compiler.resolve(),
                 cc=Path(cc), host=args.host.resolve(), library=ROOT / 'stdlib',
                 reference_library=args.upstream.resolve().parent / 'stdlib')
    for key in ('compiler', 'upstream', 'host'):
        if not files[key].is_file():
            raise ValueError(f'Missing {key} at {files[key]}')
    pins = {k: dict(path=str(v), sha256=identity(v)) for k, v in files.items()}
    for key, option in [('upstream', 'version'), ('compiler', '--version'), ('cc', '--version')]:
        pins[key]['version'] = subprocess.check_output([files[key], option], text=True).splitlines()[0]
    if not pins['upstream']['version'].startswith('goose v2026.6 '):
        raise ValueError('Expected upstream Goose v2026.6')
    if files['host'].suffix == '.py':
        import importlib.metadata
        pins['host']['engine'] = 'wasmtime ' + importlib.metadata.version('wasmtime')
    else:
        import tomllib
        lock = tomllib.loads((ROOT / 'host/rust/Cargo.lock').read_text())
        version = next(p['version'] for p in lock['package'] if p['name'] == 'wasmtime')
        pins['host']['engine_lock'] = 'wasmtime ' + version
    return files, dict(tools=pins, platform=platform.platform(), python=sys.version, limits=LIMITS,
                       output_bytes=OUTPUT, timeout=args.timeout, configurations=CONFIGS,
                       spec=json.loads((ROOT / 'tests/conformance/cases.json').read_text())['upstream']['revision'])


def invoke(cmd, cwd, stdin, timeout):
    start = time.monotonic()
    env = dict(os.environ, RAYON_NUM_THREADS='1', NO_COLOR='1', GOOSE_HOME=str(cwd / 'home'),
               TMPDIR=str(cwd), LC_ALL='C')
    command = [str(x) for x in cmd]
    issue = None
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        with subprocess.Popen(['prlimit', *LIMITS, '--', *command], cwd=cwd, stdin=subprocess.PIPE,
                              stdout=out, stderr=err, start_new_session=True, env=env) as proc:
            try:
                proc.communicate(stdin.encode(), timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                issue = 'timeout'
        if max(out.tell(), err.tell()) > OUTPUT or proc.returncode == -signal.SIGXFSZ:
            issue = 'output-limit'
        out.seek(0)
        err.seek(0)
        stdout = out.read(OUTPUT).decode(errors='surrogateescape')
        stderr = err.read(OUTPUT).decode(errors='surrogateescape')
    if not issue and proc.returncode < 0:
        issue = 'crash'
    if stderr.startswith('prlimit:'):
        issue = 'tool-error'
    return dict(command=command, seconds=round(time.monotonic() - start, 5), exit=proc.returncode,
                stdout=stdout, stderr=stderr, issue=issue)


def warnings(text):
    categories = Counter()
    for message in re.findall(r': warning: ([^\n]+)', text):
        for label in ('deprecated', 'redundant', 'copied', 'unused', 'unreachable', 'always', 'never'):
            if label in message:
                categories[label] += 1
                break
        else:
            categories[message] += 1
    return dict(categories)


def trap(text):
    if 'goose runtime error:' not in text:
        return None
    message = text.split('goose runtime error:', 1)[1].splitlines()[0].strip()
    for label in ('out of bounds', 'division by zero', 'capacity', 'overflow', 'null', 'assert'):
        if label in message:
            return label
    return message.split(' (')[0]


def observe(case, config, files, timeout, folder):
    target, opt = config.split('-')
    steps = []
    def run(command, stdin=''):
        step = invoke(command, folder, stdin, timeout)
        steps.append(step)
        return step

    def result(phase):
        last = steps[-1]
        return dict(id=case['id'], config=config, phase=last['issue'] or phase, steps=steps,
                    warnings=warnings(steps[0]['stderr']), exit=last['exit'], stdout=last['stdout'],
                    trap=trap(last['stderr']))

    (folder / 'main.goose').write_text(case['source'])
    for name, content in case.get('files', {}).items():
        if not re.fullmatch(r'lib/[a-z_]+\.(goose|build)', name):
            raise ValueError('Unexpected fixture file')
        (folder / 'lib').mkdir(exist_ok=True)
        (folder / name).write_text(content)
    stdin = case.get('stdin', '')
    if target == 'upstream':
        # TinyCC's in-process mode cannot place thread-local storage.
        if 'thread' in case.get('tags', []):
            ref = run([files['upstream'], 'build', 'main.goose', '-' + opt, '--offline',
                       '--cc', files['cc'], '-o', 'reference'])
            if not ref['issue'] and ref['exit'] == 0:
                run([folder / 'reference'], stdin)
                return result('run')
        else:
            ref = run([files['upstream'], 'run', 'main.goose', '-' + opt, '--offline'], stdin)
        if ref['exit'] and ': error:' in ref['stderr'] and not trap(ref['stderr']):
            # The reference CLI has no parse-only mode. Keep phase evidence
            # for known parser diagnostics and retain the original text.
            if re.search(r': error: (expected (?!a value of type)|unexpected token|unterminated|invalid character)', ref['stderr']):
                return result('parse-error')
            return result('type-error')
        if ref['exit'] and not trap(ref['stderr']) and ref['stderr'] and not ref['stdout']:
            return result('tool-error')
        return result('run')

    artifact = folder / 'program.wasm'
    backend = 'wasm-direct'
    if target == 'native':
        artifact = folder / 'program.c'
        backend = 'native'
    cmd = [files['compiler'], 'main.goose', '--target', backend, '--stdlib', files['library'], '-' + opt]
    if target == 'wasm64':
        cmd.append('--wasm-memory64')
    if case.get('pages', {}).get(backend):
        cmd.extend(['--wasm-initial-pages', '1', '--wasm-max-pages', str(case['pages'][backend])])
    build = run([*cmd, '--standalone', '-o', artifact])
    if build['issue'] or not artifact.is_file() and not build['exit']:
        return result('tool-error')
    if build['exit']:
        if ': error:' not in build['stderr']:
            return result('tool-error')
        if run([*cmd, '--parse'])['exit']:
            return result('parse-error')
        if run([*cmd, '--check'])['exit']:
            return result('type-error')
        return result('emit-error')
    if target == 'native':
        link = run(native_compile_command(files['cc'], '-' + opt, [], artifact, []))
        if link['exit'] or link['issue']:
            return result('tool-error')
        run([folder / 'program'], stdin)
    elif files['host'].suffix == '.py':
        run([sys.executable, files['host'], artifact], stdin)
    else:
        run([files['host'], '--no-cache', artifact], stdin)
    return result('run')


def matrix(case, files, timeout):
    rows = []
    for config in CONFIGS:
        with tempfile.TemporaryDirectory() as temp:
            rows.append(observe(case, config, files, timeout, Path(temp)))
    return rows
