"""Build an experimental Wasm64 goosew with data regions sized for self-hosting."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ['selfhost/main.goose', '--stdlib', 'stdlib', '-O2', '--wasm-memory64']


def build(compiler, output, pages):
    output.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOOSEW_DAEMON='0')
    env.pop('GOOSE_REGION_PROFILE', None)

    def run(*cmd, **extra):
        subprocess.run(cmd, cwd=ROOT, env={**env, **extra}, check=True)

    # Train and consume the profile in a single build. Region indices depend
    # on the precise source and compiler flags, so a saved profile can go stale.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        trainer = work / 'trainer.wasm'
        profile = work / 'regions.txt'
        candidate = work / 'goosew.wasm'
        reference = work / 'reference.wasm'
        trained = work / 'trained.wasm'
        rebuilt = work / 'rebuilt.wasm'
        # Wasmtime can reserve a wider address range than V8. Give the
        # instrumented compiler enough address space even for its largest array.
        run(compiler, *SOURCE, '--wasm-max-pages', '4194304', '--wasm-region-stats', '-o', trainer)
        workload = [*SOURCE, '--wasm-max-pages', '65536', '-o']
        run(compiler, *workload, reference)
        run(sys.executable, 'scripts/run_wasmtime.py', trainer, '--', *workload, trained,
            GOOSE_REGION_PROFILE=str(profile))
        if not profile.stat().st_size or trained.read_bytes() != reference.read_bytes():
            raise RuntimeError('Missing region measurements or inconsistent training output')

        run(compiler, *SOURCE, '--wasm-max-pages', str(pages),
            '--wasm-region-profile', profile, '-o', candidate)
        run('node', 'scripts/run_wasm.mjs', candidate, '--', *workload, rebuilt)
        if rebuilt.read_bytes() != reference.read_bytes():
            raise RuntimeError('The portable compiler and native compiler emitted different Wasm')
        candidate.replace(output)
        print(f'{output} ({pages} pages), verified self-build {hashlib.sha256(rebuilt.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'build/bin/goosew')
    parser.add_argument('--pages', type=int, default=32768, help='Wasm64 maximum in 64 KiB pages (default 2 GiB)')
    parser.add_argument('-o', type=Path, default=ROOT / 'build/goosew-profiled.wasm')
    args = parser.parse_args()
    if args.o.suffix != '.wasm':
        parser.error('expected a .wasm output')
    build(args.compiler.resolve(), args.o.absolute(), args.pages)
