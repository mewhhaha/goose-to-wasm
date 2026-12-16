"""Interleave builds of a frozen Goose compiler with two Linux drivers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess as sp
import tempfile
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'native-c'))
from measure import counter

BASE = 'ece5e605af51f5d449adff33f1401d9ba17daad1'
WASM = '6d225bef74d2764e4ca7ddcefaaed52dafeb4287640c52e5c503eb021f32ed15'
ROOT = Path(__file__).resolve().parents[4]
FLAGS = ['selfhost/main.goose', '--stdlib', 'stdlib']
WIDE = ['-O2', '--wasm-memory64', '--wasm-max-pages', '65536', '-o', 'out.wasm']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return usage.ru_utime + usage.ru_stime, (sum(ticks) - ticks[3] - ticks[4]) / os.sysconf('SC_CLK_TCK')


def build(command, usage=False):
    fd = counter()
    c0, busy0 = cpu()
    start = time.monotonic()
    p = sp.run(command, stdin=sp.DEVNULL, capture_output=True)
    wall = time.monotonic() - start
    c1, busy1 = cpu()
    instructions, = struct.unpack('Q', os.read(fd, 8))
    os.close(fd)
    if usage:
        assert p.returncode == 2 and b'Usage: goosew' in p.stdout + p.stderr, p.stderr[:500]
    elif p.returncode:
        raise RuntimeError(p.stderr[:500])
    return dict(instructions=instructions, ms=round(wall * 1000, 3), cpu_ms=round((c1 - c0) * 1000, 3),
                other_cpus=round((busy1 - busy0 - (c1 - c0)) / wall, 2))


def trial(driver, mode, d):
    cmd = [driver, *FLAGS]
    if mode.startswith('clang'):
        opt = '-O' + mode[-1]
        flags = ['--stdlib', 'stdlib', '--target', 'c', '--cc', 'clang-23', '--run', opt]
        # Keep the runtime and discard just the priming program's objects.
        with tempfile.TemporaryDirectory(dir=d) as tmp:
            os.environ['TMPDIR'] = tmp
            prime = sp.check_output([driver, 'examples/squares.goose', *flags, '-o', 'prime'])
            assert prime.strip() == b'sum=140'
            cache = Path(tmp) / 'goosew-c-obj'
            for obj in cache.glob('*.o'):
                if b' a runtime.c' not in sp.check_output(['nm', '-a', obj]):
                    obj.unlink()
            assert len(list(cache.glob('*.o'))) == 1
            cmd = [driver, 'selfhost/main.goose', *flags, '-o', 'compiler']
            binary = Path('compiler.bin')
            binary.unlink(missing_ok=True)
            result = build(cmd, usage=True)
            result['binary'] = digest(binary)
            binary.unlink()
            result['repeat'] = build(cmd, usage=True)
            assert result['binary'] == digest(binary)
            sp.run(['./compiler.bin', *FLAGS, *WIDE, '--jobs', '1'], check=True)
            assert digest('out.wasm') == WASM
            os.environ['TMPDIR'] = str(d)
            return result
    if mode == 'load':
        return build([*cmd, '--dump'])
    if mode == 'check':
        return build([*cmd, '--check', '-O2', '--wasm-memory64'])
    result = build([*cmd, *WIDE, '--jobs', mode])
    assert digest('out.wasm') == WASM
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--modes', nargs='+', default=['load', 'check', '1', 'auto', 'clang0', 'clang2'])
    parser.add_argument('--rounds', type=int, default=4)
    args = parser.parse_args()
    output = args.output.resolve()
    drivers = dict(before=args.before.resolve(), after=args.after.resolve())
    data = dict(base=BASE, wasm=WASM, tools={k: digest(v) for k, v in drivers.items()},
                affinity=sorted(os.sched_getaffinity(0)), trials=[])
    for tool in ['clang-23', 'ld.lld']:
        data['tools'][tool] = digest(shutil.which(tool))
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        os.environ.update(GOOSEW_DAEMON='0', TMPDIR=work)
        with sp.Popen(['git', 'archive', BASE, 'selfhost/*.goose', 'native', 'stdlib',
                       'examples/squares.goose'], cwd=ROOT, stdout=sp.PIPE) as archive:
            sp.run(['tar', 'xf', '-', '-C', d], stdin=archive.stdout, check=True)
        assert not archive.returncode
        os.chdir(d)
        for i in range(args.rounds):
            for mode in args.modes:
                for key in list(drivers)[::(-1)**i]:
                    row = trial(drivers[key], mode, d)
                    data['trials'].append(dict(mode=mode, round=i, driver=key, **row))
                    output.write_text(json.dumps(data, indent=2) + '\n')
                    print(i, mode, key, row['ms'], row['other_cpus'], flush=True)
        os.chdir(ROOT)


if __name__ == '__main__':
    main()
