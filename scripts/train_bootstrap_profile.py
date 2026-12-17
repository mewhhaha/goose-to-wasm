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
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def preview_seed(stage, seed):
    """Freeze a verified build inside the training directory for an unpublished rehearsal."""
    report = json.loads((stage / 'report.json').read_bytes())
    data = (stage / 'next-generation.c').read_bytes()
    checksum = hashlib.sha256(data).hexdigest()
    if (report['status'] != 'passed' or not report['fixed_point']
            or checksum != report['next_generation_c_sha256'] or checksum != report['executable_c_sha256']):
        raise ValueError('Preview training requires matching fixed-point C')

    compressed = gzip.compress(data, mtime=0)
    (seed / 'seed.c.gz').write_bytes(compressed)
    bundle = seed / 'sources.tar.gz'
    paths = {**report['asset_sha256'],
             **{'selfhost/' + name: digest for name, digest in report['source_sha256'].items()},
             **{'stdlib/' + name: digest for name, digest in report['stdlib_sha256'].items()}}
    with gzip.GzipFile(bundle, 'wb', mtime=0) as stream, tarfile.open(fileobj=stream, mode='w') as archive:
        for name, digest in sorted(paths.items()):
            path = stage / name.replace('selfhost/', 'sources/', 1)
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError('Preview input changed: ' + name)
            info = tarfile.TarInfo(name)
            info.size = path.stat().st_size
            with path.open('rb') as source:
                archive.addfile(info, source)

    pin = {key: report[key] for key in ('source_sha256', 'stdlib_sha256', 'asset_sha256', 'goose_optimization')}
    pin.update(schema='goose-bootstrap-seed-v1', language='C11', producer='Verified packaging preview',
               c_sha256=checksum, compressed_sha256=hashlib.sha256(compressed).hexdigest(),
               source_bundle_sha256=hashlib.sha256(bundle.read_bytes()).hexdigest())
    (seed / 'seed.json').write_text(json.dumps(pin, indent=2) + '\n')
    shutil.copyfile(stage / 'report.json', seed / 'proof.json')
    return dict(report['profile_identity'], schema='goose-bootstrap-profile-v1', c_sha256=checksum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', required=True)
    parser.add_argument('--profdata', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--preview-build', type=Path,
                        help='verified selfhost/bootstrap.py output to profile for an unpublished archive test')
    args = parser.parse_args()
    work = args.output.resolve()
    work.mkdir(parents=True, exist_ok=True)
    seed = work / 'bootstrap'
    shutil.copytree(ROOT / 'bootstrap', seed, dirs_exist_ok=True)
    if args.preview_build:
        identity = preview_seed(args.preview_build, seed)
    else:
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
    # Parallel workers share the trainer's counters. Lost increments distort
    # the branch frequencies Clang uses when optimizing the release compiler.
    subprocess.run([args.cc, '-std=gnu11', '-O2', '-fprofile-instr-generate',
                    '-fprofile-update=atomic', 'seed.c', 'flush.c',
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
