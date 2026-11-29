#!/usr/bin/env python3
"""Prepare a release seed with a profile trained on the packaging toolchain."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', required=True)
    parser.add_argument('--profdata', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    seed = work / 'bootstrap'
    shutil.copytree(ROOT / 'bootstrap', seed, dirs_exist_ok=True)
    identity = json.loads((seed / 'profile.json').read_text())
    data = gzip.decompress((seed / 'seed.c.gz').read_bytes())
    if hashlib.sha256(data).hexdigest() != identity['c_sha256']:
        raise ValueError('Profile training requires the frozen release seed')
    (work / 'seed.c').write_bytes(data)
    (work / 'flush.c').write_text(
        'int __llvm_profile_write_file(void);\n'
        '_Noreturn void __real__Exit(int);\n'
        '_Noreturn void __wrap__Exit(int code) { __llvm_profile_write_file(); __real__Exit(code); }\n')
    target = subprocess.check_output([args.cc, '-dumpmachine'], text=True).strip()
    if target != identity['target']:
        raise ValueError(f"Expected {identity['target']}, got {target}")
    subprocess.run([args.cc, '-std=gnu11', '-O2', '-fprofile-instr-generate', 'seed.c', 'flush.c',
                    '-Wl,--wrap=_Exit', '-lm', '-ldl', '-pthread', '-o', 'trainer'], cwd=work, check=True)
    wasm = ['--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536', '-O2']
    native = ['--target', 'native', '-O2']
    workloads = [('selfhost/main.goose', flags, 1) for flags in
                 [native, wasm, [*wasm, '--wasm-bundled-host'], ['--check']]]
    fixtures = ['literal-parameters/adapt', 'root-struct/owner', 'slice-pool/spans', 'defer/forms']
    for fixture in fixtures:
        flags = native if fixture == 'slice-pool/spans' else ['--target', 'wasm-direct', '-O2']
        workloads.append((f'tests/fixtures/contracts/{fixture}.goose', flags, 32))
    profiles = []
    for i, (source, flags, weight) in enumerate(workloads):
        raw = work / f'{i}.profraw'
        cmd = [work / 'trainer', source, '--stdlib', 'stdlib', *flags]
        if '--check' not in flags:
            cmd.extend(['-o', work / 'training-output'])
        subprocess.run(cmd, cwd=ROOT, env={**os.environ, 'LLVM_PROFILE_FILE': str(raw)}, check=True)
        profiles.append(f'-weighted-input={weight},{raw}')
    profile = seed / 'profile.profdata'
    subprocess.run([args.profdata, 'merge', *profiles, '-o', profile], check=True)
    identity['data_sha256'] = hashlib.sha256(profile.read_bytes()).hexdigest()
    (seed / 'profile.json').write_text(json.dumps(identity, indent=2) + '\n')


if __name__ == '__main__':
    main()
