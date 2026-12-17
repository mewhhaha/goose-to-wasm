"""Profile one existing training workload repeatedly on Snapshot 95."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(root, tmp):
    trials = []
    os.environ['GOOSEW_DAEMON'] = '0'
    for i in range(3):
        for mode in ('auto', 'serial', 'atomic'):
            trainer = root / ('atomic-training' if mode == 'atomic' else 'training') / 'trainer'
            args = ['--jobs', '1'] if mode == 'serial' else []
            raw = tmp / f'{mode}-{i}.profraw'
            profile = tmp / 'workload.profdata'
            out = tmp / 'compiler.wasm'
            sp.run([trainer, 'selfhost/main.goose', '--stdlib', 'stdlib', '--target', 'wasm-direct',
                    '--wasm-memory64', '--wasm-max-pages', '65536', '-O2', *args, '-o', out],
                   env={**os.environ, 'LLVM_PROFILE_FILE': str(raw)}, check=True, cwd=root)
            sp.run(['llvm-profdata', 'merge', '-o', profile, raw], check=True)
            # Snapshot 95's seed.c names lex_tokens g_fn36502.
            text = sp.check_output(['llvm-profdata', 'show', '--counts', '--function=g_fn36502', profile], text=True)
            name, counters = text.split('Block counts: [', 1)
            if 'seed.c:g_fn36502:' not in name:
                raise ValueError('Wrong seed')
            blocks = [int(x) for x in counters.split(']', 1)[0].split(',')]
            trials.append(dict(mode=mode, trial=i+1, trainer_sha256=digest(trainer), wasm=digest(out),
                               profile=digest(profile), entries=int(re.search(r'Function count: (\d+)', name)[1]),
                               lex_tokens_blocks_6_7=blocks[6:8]))
            out.unlink()
    if len({r['wasm'] for r in trials}) != 1:
        raise ValueError('Training output changed')
    return trials


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot95', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        args.output.write_text(json.dumps(run(args.snapshot95.resolve(), Path(tmp)), indent=1) + '\n')
