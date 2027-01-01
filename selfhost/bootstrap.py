#!/usr/bin/env python3
"""Build the Goose compiler from a checked-in, reproducible C bootstrap seed."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / 'bootstrap'


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def runtime_prefix_length(path):
    # Count decoded characters so the same universal newline handling applies
    # when reading the prefix. Older seeds have no split point.
    length = 0
    with path.open(encoding='utf-8') as source:
        for line in source:
            if length and line == '#else /* program units */\n':
                return length
            length += len(line)
    return None


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def staged_dependencies(manifest, inputs):
    try:
        rows = json.loads(manifest.read_bytes())
        # Explicit package roots outside the stage appear in loaded paths.
        # Hash the whole stage so newly present files also invalidate probes.
        loaded = {row['path']: hashlib.sha256(row['text'].encode()).hexdigest()
                  for row in rows if row.get('kind') != 'build'}
    except (FileNotFoundError, KeyError, TypeError, AttributeError, ValueError):
        return False
    return 'sources/main.goose' in loaded and loaded.items() <= inputs.items()


def reuse_toolchain(path, staged):
    receipt = path.resolve()
    data = receipt.read_bytes()
    metadata = json.loads(data)
    if (not isinstance(metadata, dict) or metadata.get('schema') != 'goose-toolchain-v2'
            or metadata.get('implementation') != 'goose' or metadata.get('fixed_point') is not True):
        raise RuntimeError('reused toolchain requires a verified Goose toolchain receipt')
    compiler_path = metadata.get('compiler')
    if not isinstance(compiler_path, str) or not Path(compiler_path).is_absolute():
        raise RuntimeError('reused toolchain receipt has no absolute compiler path')
    compiler = Path(compiler_path)
    shutil.copy2(compiler, staged)
    checksum = digest(staged)
    if checksum != metadata.get('compiler_sha256'):
        raise RuntimeError('reused toolchain compiler checksum differs')
    if not os.access(staged, os.X_OK):
        raise RuntimeError('reused toolchain compiler is not executable')
    return {'receipt': str(receipt), 'receipt_sha256': hashlib.sha256(data).hexdigest(),
            'compiler': str(compiler), 'compiler_sha256': checksum}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', type=Path, default=ROOT / 'selfhost')
    parser.add_argument('--seed-dir', type=Path, default=SEED)
    parser.add_argument('--stdlib', type=Path, default=ROOT / 'stdlib')
    parser.add_argument('--native-dir', type=Path, default=ROOT / 'native')
    parser.add_argument('--gosling-dir', type=Path, help='link the compiler with these sources into the executable, for --compiler gosling')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'build' / 'selfhost')
    parser.add_argument('--cc', default=os.environ.get('CC', 'clang'))
    parser.add_argument('--optimization', type=int, choices=(0, 1, 2), default=2,
                        help='Goose optimization level for compiler emission (default: 2)')
    parser.add_argument('--verify', action='store_true', help='require identical next-generation C output')
    parser.add_argument('--seed-only', action='store_true', help='build the frozen seed, without compiling current sources')
    parser.add_argument('--reuse-toolchain', type=Path,
                        help='start from a local verified toolchain.json and verify the new build')
    parser.add_argument('--timeout', type=float, default=900)
    parser.add_argument('--cache-dir', type=Path,
                        help='reuse native builds and closed seed emissions for identical inputs')
    parser.add_argument('--jobs', type=int, default=1,
                        help='compile C that marks its units (native/units.h) as this many program units '
                             'in parallel, without a profile; development builds only (default: 1)')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be at least 1')
    if args.seed_only and args.reuse_toolchain:
        parser.error('--seed-only and --reuse-toolchain cannot be combined')
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = {'schema': 'goose-bootstrap-v2', 'status': 'running', 'commands': [],
              'goose_optimization': args.optimization,
              'requested_goose_optimization': args.optimization}

    recording = threading.Lock()

    def command(argv, name, cwd=out, allow_failure=False):
        argv = list(map(str, argv))
        started = time.monotonic()
        # The older compiler's threads and its daemon are in C that only it writes.
        result = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, env={**os.environ, 'GOOSEW_COMPILER': 'classic'},
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=args.timeout)
        (out / (name + '.stdout')).write_bytes(result.stdout)
        (out / (name + '.stderr')).write_bytes(result.stderr)
        row = {'name': name, 'command': argv, 'cwd': str(cwd), 'exit_code': result.returncode,
               'seconds': time.monotonic() - started,
               'stdout_sha256': hashlib.sha256(result.stdout).hexdigest(),
               'stderr_sha256': hashlib.sha256(result.stderr).hexdigest()}
        with recording:
            report['commands'].append(row)
            save(out / 'report.json', report)
        if result.returncode and not allow_failure:
            raise RuntimeError(name + ' failed: ' + result.stderr[-4000:].decode(errors='replace'))
        return result

    try:
        seed = args.seed_dir.resolve()
        pin = json.loads((seed / 'seed.json').read_bytes())
        compressed = seed / 'seed.c.gz'
        bundle = seed / 'sources.tar.gz'
        if digest(compressed) != pin['compressed_sha256']:
            raise RuntimeError('bootstrap seed checksum differs')
        if digest(bundle) != pin['source_bundle_sha256']:
            raise RuntimeError('bootstrap source bundle checksum differs')
        c_source = out / 'seed.c'
        with gzip.open(compressed, 'rb') as source, c_source.open('wb') as output:
            shutil.copyfileobj(source, output, length=256 * 1024)
        if digest(c_source) != pin['c_sha256']:
            raise RuntimeError('decompressed bootstrap seed checksum differs')
        cc = shutil.which(args.cc)
        if not cc:
            raise RuntimeError('C compiler not found: ' + args.cc)
        cc = Path(cc).resolve()
        report.update(seed_c_sha256=pin['c_sha256'], cc=str(cc), cc_sha256=digest(cc),
                      bootstrap_source_sha256=pin['source_sha256'],
                      input_sha256={str(p): digest(p) for p in [Path(__file__), seed / 'seed.json', compressed, bundle, cc]})
        report['cc_version'] = command([cc, '--version'], 'cc-version').stdout.decode(errors='replace')
        report['cc_target'] = command([cc, '-dumpmachine'], 'cc-target').stdout.decode().strip()
        target_lower = report['cc_target'].lower()
        is_windows = sys.platform == 'win32' or 'windows' in target_lower or 'mingw' in target_lower
        is_macos = sys.platform == 'darwin' or 'darwin' in target_lower or 'apple' in target_lower
        if is_windows:
            base_flags = ['-std=gnu11', '-O2', '-lm']
        elif is_macos:
            base_flags = ['-std=gnu11', '-O2', '-lm', '-lpthread']
        else:
            base_flags = ['-std=gnu11', '-O2', '-lm', '-ldl', '-pthread']
        exe_suffix = '.exe' if is_windows else ''
        clang = re.search(r'\bclang version (\d+)\.', report['cc_version'])
        identity = {'clang_major': None, 'target': report['cc_target'],
                    'base_flags': base_flags, 'c_basename': 'seed.c'}
        if clang:
            identity['clang_major'] = int(clang.group(1))
        report['profile_identity'] = identity
        profile = None
        profile_reason = 'optional profile metadata absent'
        metadata_path = seed / 'profile.json'
        data_path = seed / 'profile.profdata'
        if metadata_path.is_file():
            report['input_sha256'][str(metadata_path)] = digest(metadata_path)
            try:
                profile = json.loads(metadata_path.read_bytes())
                if not isinstance(profile, dict):
                    raise ValueError('metadata must be an object')
                if data_path.is_file():
                    report['input_sha256'][str(data_path)] = digest(data_path)
                else:
                    profile_reason = 'profile data absent'
                    profile = None
            except (ValueError, OSError) as error:
                profile_reason = 'invalid profile metadata: ' + str(error)
                profile = None
        report['builds'] = {}
        cache = args.cache_dir.resolve() if args.cache_dir else None

        def emit_seed(executable, invocation, generated, inputs):
            argv = [executable, *invocation, '-o', generated]
            if cache is None:
                command(argv, 'compile-goose')
                return
            material = {'schema': 'goose-seed-emission-v1', 'seed_sha256': digest(executable),
                        'invocation': invocation, 'inputs': inputs}
            key = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
            entry = cache / 'emissions' / (key + '.c.gz')
            try:
                with gzip.open(entry, 'rb') as source, generated.open('wb') as output:
                    shutil.copyfileobj(source, output)
            except (FileNotFoundError, gzip.BadGzipFile, EOFError, zlib.error):
                generated.unlink(missing_ok=True)
            else:
                report['seed_emission_cache'] = {'hit': True, 'key': key}
                return
            help_result = command([executable, '--help'], 'seed-help', allow_failure=True)
            if help_result.returncode or b'--wasm-deps' not in help_result.stdout:
                command(argv, 'compile-goose')
                return
            manifest = out / 'seed-dependencies.json'
            result = command([*argv, '--wasm-deps', manifest], 'compile-goose')
            if result.stdout or result.stderr or not staged_dependencies(manifest, inputs):
                return
            entry.parent.mkdir(parents=True, exist_ok=True)
            descriptor, path = tempfile.mkstemp(dir=entry.parent)
            pending = Path(path)
            try:
                with (os.fdopen(descriptor, 'wb') as temporary,
                      gzip.GzipFile(fileobj=temporary, filename='', mode='wb', compresslevel=1, mtime=0) as output,
                      generated.open('rb') as source):
                    shutil.copyfileobj(source, output)
                pending.replace(entry)
            finally:
                pending.unlink(missing_ok=True)
            report['seed_emission_cache'] = {'hit': False, 'key': key}

        def reuse(recipe, c_hash, executable, row, produce):
            # An executable is a function of its C, the C compiler and the
            # command (profile data included); with --cache-dir, identical
            # builds copy the earlier result. produce() returns whether it built.
            if cache is None:
                return produce()
            material = {'c_sha256': c_hash, 'cc_sha256': report['cc_sha256'], 'cc_version': report['cc_version'],
                        'recipe': recipe}
            key = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
            entry = cache / key
            if entry.is_file():
                pending = Path(str(executable) + '.cached')
                shutil.copyfile(entry, pending)
                pending.chmod(0o755)
                pending.replace(executable)
                row['cache'] = {'hit': True, 'key': key}
                return True
            if not produce():
                return False
            cache.mkdir(parents=True, exist_ok=True)
            pending = cache / (key + '.' + str(os.getpid()) + '.tmp')
            shutil.copyfile(executable, pending)
            pending.replace(entry)
            row['cache'] = {'hit': False, 'key': key}
            return True

        objects = []
        object_checksums = {}

        def build_gosling(compiler):
            # A second Goose program in the same executable. Its C has no names
            # in common with the compiler's but main.
            stage = out / 'gosling'
            stage.mkdir()
            inputs = {}
            for path in sorted(args.gosling_dir.resolve().iterdir()):
                if path.suffix in ('.goose', '.c', '.h'):
                    shutil.copyfile(path, stage / path.name)
                    inputs[path.name] = report['input_sha256'][str(path)] = digest(path)
            shutil.copytree(args.stdlib.resolve(), stage / 'stdlib')
            command([compiler, 'main.goose', '--stdlib', 'stdlib', '--target', 'c', '--standalone', '-O2', '-o', 'gosling.c'],
                    'compile-gosling', cwd=stage)
            command([cc, *base_flags[:2], '-w', '-Dmain=gosling_main', '-c', 'gosling.c', '-o', 'gosling.o'], 'build-gosling', cwd=stage)
            command([cc, *base_flags[:2], '-DGOSLING_INSIDE', '-c', 'native.c', '-o', 'native.o'], 'build-gosling-native', cwd=stage)
            objects.extend(stage / name for name in ('gosling.o', 'native.o'))
            if 'linux' in target_lower:
                objects.append('-Wl,--wrap=system')
            object_checksums.update(gosling_c_sha256=digest(stage / 'gosling.c'), gosling_native_sha256=inputs['native.c'])
            report.update(gosling_sha256=inputs, **object_checksums)

        def build(source, executable, name, optimization):
            # LLVM keys internal functions by the translation unit basename.
            # Keep original inputs intact and compile each stage as seed.c.
            stage = out / ('cc-' + name)
            stage.mkdir()
            staged_c = stage / 'seed.c'
            shutil.copyfile(source, staged_c)
            c_hash = digest(staged_c)
            row = {'c_sha256': c_hash, 'goose_optimization': optimization,
                   'profile_used': False, 'profile_reason': profile_reason}
            report['builds'][name] = row
            driver_defines = ['-DGS_NO_HIGH_WATER=1'] if name != 'build-seed' else []
            # Keep the frozen translation unit and its profile unchanged.
            # Only the Linux driver links the region policy.
            recipe = {'flags': [*base_flags, *driver_defines], **object_checksums}
            link = []
            if re.fullmatch(r'x86_64(-[a-z0-9_]+)?-linux-gnu', target_lower):
                regions = Path(__file__).with_name('compiler_regions.c').resolve()
                checksum = digest(regions)
                report['input_sha256'][str(regions)] = checksum
                link = ['regions.o', '-Wl,--wrap=mmap', '-Wl,--wrap=mprotect', '-Wl,--wrap=madvise']
                recipe.update(regions_sha256=checksum, link=link)
                row['regions_sha256'] = checksum

            runtime_end = runtime_prefix_length(staged_c) if args.jobs > 1 else None
            if runtime_end is not None:
                # Development builds: units compile at once, and the profile,
                # keyed by one translation unit's functions, does not apply.
                row.update(units=args.jobs, profile_reason='compiled as ' + str(args.jobs) + ' units without profile')
                def units():
                    with staged_c.open(encoding='utf-8') as source:
                        (stage / 'runtime.c').write_text(source.read(runtime_end) + '#endif\n', encoding='utf-8')
                    compiles = [([cc, *base_flags[:2], *driver_defines, '-DG_RUNTIME_UNIT', '-c', 'runtime.c', '-o', 'runtime.o'], name + '-runtime')]
                    for unit in range(args.jobs):
                        compiles.append(([cc, *base_flags[:2], *driver_defines, f'-DG_UNITS={args.jobs}', f'-DG_UNIT={unit}', '-c', 'seed.c',
                                          '-o', f'unit{unit}.o'], f'{name}-unit{unit}'))
                    if link:
                        compiles.append(([cc, *base_flags[:2], *driver_defines, '-c', regions, '-o', 'regions.o'], f'{name}-regions'))
                    with ThreadPoolExecutor(len(compiles)) as pool:
                        list(pool.map(lambda job: command(*job, cwd=stage), compiles))
                    command([cc, *base_flags[:2], 'runtime.o', *(f'unit{unit}.o' for unit in range(args.jobs)),
                             *link, *objects, *base_flags[2:], '-o', executable], name, cwd=stage)
                    return True
                reuse(dict(recipe, units=args.jobs), c_hash, executable, row, units)
                return row
            matched = False
            if not clang:
                row['profile_reason'] = 'C compiler is not Clang'
            elif profile is not None:
                expected = dict(identity, schema='goose-bootstrap-profile-v1', c_sha256=c_hash)
                differing = [key for key, value in expected.items() if profile.get(key) != value]
                if differing:
                    row['profile_reason'] = 'profile identity differs: ' + ', '.join(differing)
                elif digest(data_path) != profile.get('data_sha256'):
                    row['profile_reason'] = 'profile data checksum differs'
                else:
                    matched = True
            def compile_driver(extra=()):
                if link and not (stage / 'regions.o').exists():
                    command([cc, *base_flags[:2], *driver_defines, '-c', regions, '-o', 'regions.o'],
                            'regions-' + name, cwd=stage)
                argv = [cc, *base_flags[:2], 'seed.c', *link, *objects, *base_flags[2:], *driver_defines, '-o', executable, *extra]
                return command(argv, name + ('-profile' if extra else ''), cwd=stage,
                               allow_failure=bool(extra)).returncode == 0

            if matched:
                profile_flags = ['-fprofile-instr-use=' + str(data_path),
                                 '-Werror=profile-instr-out-of-date',
                                 '-Werror=profile-instr-missing',
                                 '-Werror=profile-instr-unprofiled']
                if reuse(dict(recipe, profile_sha256=digest(data_path), profile_flags=profile_flags[1:]),
                         c_hash, executable, row, lambda: compile_driver(profile_flags)):
                    row.update(profile_used=True, profile_reason='exact profile identity matched',
                               profile_sha256=digest(data_path))
                    return row
                row['profile_reason'] = 'profile compilation failed; compiled without profile'
                row['profile_failed_command'] = report['commands'][-1]
            reuse(recipe, c_hash, executable, row, compile_driver)
            return row

        seed_executable = out / ('seed' + exe_suffix)
        if args.reuse_toolchain:
            reused = reuse_toolchain(args.reuse_toolchain, seed_executable)
            report['reused_toolchain'] = reused
            report['input_sha256'].update({reused['receipt']: reused['receipt_sha256'],
                                           reused['compiler']: reused['compiler_sha256']})
        else:
            actual_build = build(c_source, seed_executable, 'build-seed', pin.get('goose_optimization', 0))
        executable = out / ('goosew' + exe_suffix)
        if args.seed_only:
            shutil.copyfile(seed_executable, executable)
            executable.chmod(0o755)
            report['source_kind'] = 'frozen-bootstrap-seed'
            report['goose_optimization'] = pin.get('goose_optimization', 0)
        else:
            sources = out / 'sources'
            sources.mkdir()
            for path in sorted(args.source_dir.resolve().glob('*.goose')):
                shutil.copyfile(path, sources / path.name)
            if not (sources / 'main.goose').is_file():
                raise RuntimeError('compiler source directory has no main.goose')
            library = out / 'stdlib'
            shutil.copytree(args.stdlib.resolve(), library)
            source_hashes = {p.name: digest(p) for p in sources.glob('*.goose')}
            library_hashes = {p.relative_to(library).as_posix(): digest(p) for p in library.rglob('*') if p.is_file()}
            assets = {}
            for source in sources.glob('*.goose'):
                for match in re.finditer(r'\bembed_file\(\s*"\.\./native/([^"\n]+)"\s*\)', source.read_text(encoding='utf-8')):
                    relative = Path(match.group(1))
                    if relative.is_absolute() or '..' in relative.parts:
                        raise RuntimeError('invalid native runtime asset path: ' + str(relative))
                    original = args.native_dir.resolve() / relative
                    target = out / 'native' / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(original, target)
                    assets['native/' + relative.as_posix()] = digest(target)
                    report['input_sha256'][str(original)] = digest(original)
            report.update(source_kind='current-goose-sources', source_sha256=source_hashes,
                          asset_sha256=assets,
                          stdlib_sha256={name: checksum for name, checksum in library_hashes.items() if name.endswith('.goose')})
            seed_library = pin.get('stdlib_sha256')
            if seed_library is None:
                seed_library = {}
                with tarfile.open(bundle) as archive:
                    for member in archive:
                        if member.isfile() and member.name.startswith('stdlib/') and member.name.endswith('.goose'):
                            data = archive.extractfile(member).read()
                            seed_library[member.name.removeprefix('stdlib/')] = hashlib.sha256(data).hexdigest()
            if args.gosling_dir:
                build_gosling(seed_executable)
            generated = out / 'compiler.c'
            invocation = ['sources/main.goose', '--stdlib', 'stdlib', '--target', 'native', f'-O{args.optimization}']
            if (args.reuse_toolchain is None and source_hashes == pin['source_sha256'] and
                    report['stdlib_sha256'] == seed_library and
                    assets == pin.get('asset_sha256', {}) and
                    pin.get('goose_optimization', 0) == args.optimization):
                shutil.copyfile(c_source, generated)
                report['seed_matches_sources'] = True
                if objects:
                    actual_build = build(generated, executable, 'build-goose', args.optimization)
                else:
                    shutil.copyfile(seed_executable, executable)
                    executable.chmod(0o755)
            else:
                inputs = {**assets, **{'sources/' + name: checksum for name, checksum in source_hashes.items()},
                          **{'stdlib/' + name: checksum for name, checksum in library_hashes.items()}}
                emit_seed(seed_executable, invocation, generated, inputs)
                actual_build = build(generated, executable, 'build-goose', args.optimization)
            report['generated_c_sha256'] = digest(generated)
            if args.verify or args.reuse_toolchain:
                following = out / 'next-generation.c'
                command([executable, *invocation, '-o', following], 'verify-selfhost')
                report['next_generation_c_sha256'] = digest(following)
                if digest(generated) != report['next_generation_c_sha256']:
                    # A changed backend can legitimately emit different C from
                    # the older seed. Compare two generations of that backend.
                    second = out / ('next-generation' + exe_suffix)
                    actual_build = build(following, second, 'build-next-generation', args.optimization)
                    third = out / 'third-generation.c'
                    command([second, *invocation, '-o', third], 'verify-next-generation')
                    report['third_generation_c_sha256'] = digest(third)
                    if digest(following) != report['third_generation_c_sha256']:
                        raise RuntimeError('self-hosted C output differs between generations')
                    pending = out / ('.verified-goosew' + exe_suffix)
                    shutil.copyfile(second, pending)
                    pending.chmod(0o755)
                    pending.replace(executable)
                report['fixed_point'] = True
        report['executable_build'] = actual_build
        report['goose_optimization'] = actual_build['goose_optimization']
        report['profile_used'] = actual_build['profile_used']
        report['executable_c_sha256'] = actual_build['c_sha256']
        report['input_sha256_after'] = {path: digest(path) for path in report['input_sha256']}
        if report['input_sha256_after'] != report['input_sha256']:
            raise RuntimeError('bootstrap inputs changed during the build')
        report.update(status='passed', executable=str(executable), executable_sha256=digest(executable))
    except BaseException as error:
        report.update(status='failed', error=type(error).__name__ + ': ' + str(error))
        save(out / 'report.json', report)
        print(report['error'], file=sys.stderr)
        return 1
    save(out / 'report.json', report)
    print(executable)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
