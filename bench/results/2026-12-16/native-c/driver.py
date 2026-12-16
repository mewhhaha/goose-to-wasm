"""Time the default Linux drivers, including split C compilation and linking."""
import argparse
import ctypes
import itertools
import json
import os
from pathlib import Path
import platform
import select
import shutil
import struct
import subprocess as sp
import tempfile
from time import perf_counter_ns

from measure import PROGRAMS, ROOT, digest


def native(command, output):
    # --run removes OUTPUT.bin.units after the link and before executing OUTPUT.bin.
    # Watch the parent before launch so even a cache hit cannot race the observer.
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'inotify_init1')
    try:
        if libc.inotify_add_watch(fd, os.fsencode(output.parent), 0x200) < 0:  # IN_DELETE
            raise OSError(ctypes.get_errno(), 'inotify_add_watch')
        name = os.fsencode(output.name + '.bin.units')
        with tempfile.TemporaryFile(dir=output.parent) as stdout, tempfile.TemporaryFile(dir=output.parent) as stderr:
            start = perf_counter_ns()
            with sp.Popen(command, stdout=stdout, stderr=stderr, stdin=sp.DEVNULL) as proc:
                pidfd = os.pidfd_open(proc.pid)
                try:
                    elapsed = None
                    while elapsed is None and fd in select.select([fd, pidfd], [], [])[0]:
                        buf = os.read(fd, 65536)
                        now = perf_counter_ns()
                        pos = 0
                        while pos < len(buf):
                            _, mask, _, size = struct.unpack_from('iIII', buf, pos)
                            pos += 16
                            if mask & 0x40000000 and buf[pos:pos + size].rstrip(b'\0') == name:
                                elapsed = round((now - start) / 1000)
                            pos += size
                finally:
                    os.close(pidfd)
            stderr.seek(0)
            stdout.seek(0)
            if elapsed is None or not Path(str(output) + '.bin').is_file():
                raise RuntimeError(f'Missing split build or link failed: {stderr.read().decode()}')
            return elapsed, proc.returncode, stdout.read(), stderr.read()
    finally:
        os.close(fd)


def build(command):
    start = perf_counter_ns()
    sp.run(command, stdin=sp.DEVNULL, capture_output=True, check=True)
    return round((perf_counter_ns() - start) / 1000)


def objects(folder):
    result = {}
    for path in folder.glob('*.o'):
        symbols = sp.check_output(['nm', '-a', path], text=True)
        name, = [line.split()[-1] for line in symbols.splitlines() if ' a ' in line and line.endswith('.c')]
        result[name] = path
    if 'runtime.c' not in result or 'unit-entry.c' not in result:
        raise ValueError(f'Unexpected C units: {result}')
    return result


def wasm(args, i, name, src, out, pin, expected, row):
    for key in (['wasm', 'aot'] if i % 2 == 0 else ['aot', 'wasm']):
        target = 'wasm-direct' if key == 'wasm' else 'aot-x64'
        row[key].append(build([args.after, src, '--stdlib', ROOT / 'stdlib',
                               '--target', target, '-O2', '-o', out]))
        if key == 'wasm':
            if digest(out) != pin['wasm']:
                raise ValueError(f'{name} Wasm mismatch')
        elif sp.check_output([out]) != expected.read_bytes():
            raise ValueError(f'{name} AOT mismatch')
        out.unlink()


def interleaved(args, folder, drivers, report, ref):
    """Cycle through all eight programs each round with only runtime objects cached."""
    orders = list(itertools.permutations(drivers))
    stamps = {}
    for key in drivers:
        (folder / key).mkdir()
    os.environ['GOOSE_HOME'] = str(folder / 'home')
    report['load_by_round'] = []
    for i in range(-1, len(orders)):
        # One untimed primer, then reverse traversal and rotate the starting point.
        names = PROGRAMS[i:] + PROGRAMS[:i]
        if i >= 0:
            report['load_by_round'].append(os.getloadavg())
        for name in (['squares'] if i < 0 else names[::1 if i % 2 == 0 else -1]):
            src = ROOT / f'examples/{name}.goose'
            expected = ROOT / f'examples/expected/{name}.out'
            row = report['examples'][name]
            out = folder / 'program'
            if i >= 0:
                os.environ['TMPDIR'] = str(folder)
                wasm(args, i, name, src, out, ref['examples'][name], expected, row)
            for key in orders[(i + PROGRAMS.index(name)) % len(orders)]:
                work = folder / key
                os.environ['TMPDIR'] = str(work)
                cmd = command(drivers, args, key, src, out)
                if key == 'upstream':
                    us = build(cmd)
                    result = sp.check_output([out])
                    out.unlink()
                    rt, = (folder / 'home/build/runtime').rglob('goose_runtime.o')
                    shutil.rmtree(folder / 'home/build/prog')
                else:
                    us, status, result, errors = native(cmd, out)
                    if status:
                        raise RuntimeError(errors.decode())
                    (folder / 'program.bin').unlink()
                    files = objects(work / 'goosew-c-obj')
                    if i >= 0 and sorted(files) != row['units'].setdefault(key, sorted(files)):
                        raise ValueError('Unstable split')
                    rt = files.pop('runtime.c')
                    for path in files.values():
                        path.unlink()
                if result != expected.read_bytes():
                    raise ValueError(f'{name} {key} output mismatch')
                if i < 0:
                    stamps[key] = (rt, rt.stat().st_mtime_ns)
                elif stamps[key] != (rt, rt.stat().st_mtime_ns):
                    raise ValueError(f'{key} runtime recompiled')
                else:
                    row[key]['runtime'].append(us)
        print('Round', i + 1, os.getloadavg(), flush=True)


def command(drivers, args, key, src, out):
    cmd = ([drivers[key], 'build', src, '--stdlib', args.upstream / 'stdlib'] if key == 'upstream'
           else [drivers[key], src, '--stdlib', ROOT / 'stdlib', '--target', 'c', '--run'])
    return cmd + ['--cc', 'clang', '-O2', '-o', out]


def examples(args, folder):
    ref = json.loads(args.reference.read_text())
    drivers = dict(before=args.before, after=args.after, upstream=args.upstream / 'goose')
    tools = dict(**drivers, aot=args.aot, **{k: Path(shutil.which(k)) for k in ('clang', 'ld', 'ld.lld')})
    hashes = {k: digest(v) for k, v in tools.items()}
    for key, value in ref['tools'].items():
        if hashes[key] != value:
            raise ValueError(f'{key} differs from the single-CPU run')
    for key, directory in [('goosew', ROOT / 'stdlib'), ('upstream', args.upstream / 'stdlib')]:
        if {p.name: digest(p) for p in directory.glob('*.goose')} != ref['stdlib'][key]:
            raise ValueError(f'{key} library changed')
    os.environ.update(GOOSEW_DAEMON='0', WTIME_AOT_BIN=str(args.aot))
    report = dict(host=platform.platform(), cpus=sorted(os.sched_getaffinity(0)), tools=hashes,
                  load_start=os.getloadavg(), examples={})
    for name in PROGRAMS:
        src = ROOT / f'examples/{name}.goose'
        expected = ROOT / f'examples/expected/{name}.out'
        pin = ref['examples'][name]
        if digest(src) != pin['source'] or digest(expected) != pin['expected']:
            raise ValueError(f'{name} input changed')
        row = dict(wasm=[], aot=[], units={})
        for key in drivers:
            row[key] = dict(runtime=[]) if args.interleave else dict(cold=[], runtime=[], repeat=[])
        report['examples'][name] = row
        if args.interleave:
            continue
        for i, order in enumerate(itertools.permutations(drivers)):
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                work = Path(tmp)
                out = work / 'program'
                os.environ.update(TMPDIR=tmp, GOOSE_HOME=str(work / 'home'))
                wasm(args, i, name, src, out, pin, expected, row)
                for key in order:
                    upstream = key == 'upstream'
                    cmd = command(drivers, args, key, src, out)
                    cache = work / 'goosew-c-obj'
                    for phase in ('cold', 'runtime', 'repeat'):
                        if upstream:
                            us = build(cmd)
                            result = sp.check_output([out])
                            out.unlink()
                            if phase == 'cold':
                                runtime, = (work / 'home/build/runtime').rglob('goose_runtime.o')
                                runtime_time = runtime.stat().st_mtime_ns
                                shutil.rmtree(work / 'home/build/prog')
                            elif runtime.stat().st_mtime_ns != runtime_time:
                                raise ValueError('Upstream runtime recompiled')
                        else:
                            us, status, result, errors = native(cmd, out)
                            if status:
                                raise RuntimeError(errors.decode())
                            (work / 'program.bin').unlink()
                            if phase == 'cold':
                                files = objects(cache)
                                if sorted(files) != row['units'].setdefault(key, sorted(files)):
                                    raise ValueError('Unstable split')
                                for unit, path in files.items():
                                    if unit != 'runtime.c':
                                        path.unlink()
                                rt = files['runtime.c']
                                rt_time = rt.stat().st_mtime_ns
                            elif phase == 'runtime':
                                stamps = {p: p.stat().st_mtime_ns for p in cache.glob('*.o')}
                                if set(stamps) != set(files.values()) or stamps[rt] != rt_time:
                                    raise ValueError('Runtime cache mismatch')
                            elif stamps != {p: p.stat().st_mtime_ns for p in cache.glob('*.o')}:
                                raise ValueError('Repeat build changed cached objects')
                        if result != expected.read_bytes():
                            raise ValueError(f'{name} {key} {phase} output mismatch')
                        row[key][phase].append(us)
                    if not upstream:
                        shutil.rmtree(cache)
        print(name, row['after'], flush=True)
    if args.interleave:
        interleaved(args, folder, drivers, report, ref)
    report['load_end'] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=1) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interleave', action='store_true', help='rotate programs with a cached runtime')
    parser.add_argument('--reference', type=Path, default=Path(__file__).with_name('results.json'),
                        help='single-CPU results from measure.py for input, tool and output checks')
    for name in ['before', 'after', 'upstream', 'aot', 'output']:
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
        examples(args, Path(temp))
