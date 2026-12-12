"""Reproduce the two native compilers and their AOT libraries in a new directory."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASE = '95b22b55f10f337d9274e419b6d47192964e3639'
ENGINE = '2dc65a8183da132842d2317e9bb56d0d79fca216'
INPUT = 'aeb051c4d6aace8fea3663910425b069433c6cba'


def extract(repo, rev, dest, *paths):
    dest.mkdir()
    with subprocess.Popen(['git', 'archive', rev, *paths], cwd=repo, stdout=subprocess.PIPE) as stream:
        subprocess.run(['tar', 'xf', '-'], stdin=stream.stdout, cwd=dest, check=True)
        if stream.wait():
            raise RuntimeError(f'Could not extract {rev}')


def patch(dest, name):
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', HERE/name], cwd=dest, check=True)


def stage(root, wtime, compiler):
    root.mkdir()
    extract(REPO, INPUT, root/'frozen', 'selfhost/*.goose', 'native', 'stdlib')
    extract(REPO, BASE, root/'src', 'selfhost/*.goose', 'stdlib', 'native', 'host/wtime-aot-ffi')
    extract(wtime, ENGINE, root/'wt', 'Cargo.toml', 'Cargo.lock', 'crates', 'tools/wtime-aot')
    shutil.copytree(root/'src/host/wtime-aot-ffi', root/'ffi')
    patch(root/'wt', 'decode.patch')
    patch(root/'ffi', 'ffi.patch')
    shutil.copyfile(HERE/'Cargo.lock.in', root/'ffi/Cargo.lock')
    shutil.copyfile(HERE/'probe.h', root/'probe.h')
    for target in ['stock','overlap']:
        if target == 'overlap':
            patch(root/'src', 'driver.patch')
        out = root/(target+'.c')
        subprocess.run([compiler, 'selfhost/main.goose', '--stdlib', 'stdlib', '--target', 'c',
                        '-O2', '--jobs', '8', '-o', out], cwd=root/'src', check=True)
    # Route only this experimental binary's private native bridge to the probe.
    source = out.read_text()
    marker = 'static int64_t g_wtime_aot_emit('
    pos = source.index('\n#endif\n', source.index(marker)) + len('\n#endif\n')
    if source.count('return g_wtime_aot_emit(') != 1:
        raise RuntimeError('Unexpected compiler bridge')
    source = source[:pos] + '#include "probe.h"\n' + source[pos:]
    out.write_text(source.replace('return g_wtime_aot_emit(', 'return g_probe('))


def build(root):
    for target in ['stock','overlap']:
        subprocess.run(['clang', '-O2', '-std=gnu11', '-fno-strict-aliasing', '-ffp-contract=off',
                        '-pthread', target+'.c', '-ldl', '-lm', '-o', target], cwd=root, check=True)
    stock = root/'src/host/wtime-aot-ffi'
    for lib in [stock, root/'ffi']:
        subprocess.run(['cargo', '+1.99.1', 'build', '--locked', '--release',
                        '--target-dir', lib/'target'], cwd=lib, check=True)
    shutil.copyfile(stock/'target/release/libgoose_wtime_aot.so', root/'stock.so')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('wtime', type=Path, help='local wtime repository with the pinned commit')
    parser.add_argument('compiler', type=Path, help='unprofiled native goosew')
    args = parser.parse_args()
    os.environ['GOOSEW_DAEMON'] = '0'
    stage(args.root.resolve(), args.wtime.resolve(), args.compiler.resolve())
    build(args.root.resolve())
