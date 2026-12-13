"""Build the experimental cold x64 host without changing either checkout."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
HOST = HERE.parent
REPO = 'https://github.com/mewhhaha/wtime'
# Use the same engine as the normal runner. ShortRun and FastCompile are both upstream.
REV = (HOST / 'Cargo.lock').read_text().split(f'git+{REPO}?rev=', 1)[1].split('#', 1)[0]
NAME = 'goose-wtime-aot-cold'


def run(*cmd, cwd):
    subprocess.run(cmd, check=True, cwd=cwd)


def build(directory, source, check, quick=False):
    if source is None:
        source = directory / 'source'
        run('git', 'init', '--quiet', source, cwd=directory)
        run('git', 'fetch', '--depth=1', REPO, REV, cwd=source)
    engine = directory / 'engine'
    engine.mkdir()
    with subprocess.Popen(['git', 'archive', REV, 'Cargo.*', 'crates', 'tools/wtime-aot'],
                          stdout=subprocess.PIPE, cwd=source) as stream:
        subprocess.run(['tar', 'xf', '-'], stdin=stream.stdout, check=True, cwd=engine)
        if stream.wait():
            raise RuntimeError(f'wtime checkout must contain {REV}')
    if quick:
        run('patch', '--batch', '--fuzz=0', '-p1', '-i', HERE / 'quick.patch', cwd=engine)
    runner = directory / 'runner'
    shutil.copytree(HOST / 'src', runner / 'src')
    for file in ('file_range.rs', 'threads.rs', 'wtime/src/float.rs'):
        (directory / file).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(HOST.parent / file, directory / file)
    run('patch', '--batch', '--fuzz=0', '-p1', '-i', HERE / 'host.patch', cwd=runner)
    if quick:
        main = runner / 'src/main.rs'
        text = main.read_text()
        for old, new in [('OptLevel::ShortRun', 'OptLevel::FastCompile'),
                         ('x64 short run', 'x64 fast compile'),
                         ('wtaot-cold-', 'wtaot-quick-'),
                         ('goose-wtime-aot-cold', 'goose-wtime-aot-quick')]:
            if text.count(old) != 1:
                raise ValueError(f'Unexpected runner source at {old}')
            text = text.replace(old, new)
        main.write_text(text)
    shutil.copyfile(HERE / 'Cargo.lock.in', runner / 'Cargo.lock')
    (runner / 'Cargo.toml').write_text(f'''[package]
name = "{NAME}"
version = "0.1.0"
edition = "2024"

[dependencies]
wtime-aot-host = {{ path = "../engine/tools/wtime-aot/host" }}
''')
    if check:
        tests = ('cargo', '+1.99.0', 'test', '--locked', '--release', '--test')
        host = engine / 'tools/wtime-aot/host'
        run(*tests, 'fast_compile' if quick else 'short_run', cwd=host)
        if quick:
            run(*tests, 'store_suite', 'memory_copy_uses_resolved_ranges', cwd=host)
    run('cargo', '+1.99.1', 'build', '--locked', '--release', cwd=runner)
    return Path(os.environ['CARGO_TARGET_DIR']) / 'release' / NAME


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--wtime', type=Path, help='read the pinned commit from an existing git checkout')
    cli.add_argument('--check', action='store_true', help='also run the engine tests for this mode')
    cli.add_argument('--quick', action='store_true', help='use the experimental per-function SSA compiler')
    cli.add_argument('-o', type=Path)
    args = cli.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        cli.error('the cold host experiment requires Linux x86-64')
    name = 'goose-wtime-aot-quick' if args.quick else NAME
    dest = (args.o or HOST / 'target/release' / name).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp)
        os.environ['CARGO_TARGET_DIR'] = str(root / 'target')
        binary = build(root, args.wtime, args.check, args.quick)
        binary.replace(dest)
    print(dest)
