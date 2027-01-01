#!/usr/bin/env python3
"""Build Goose programs or compact a WebAssembly module for distribution."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def invoke(command, verbose=False):
    command = list(map(str, command))
    if verbose:
        print(subprocess.list2cmdline(command), file=sys.stderr)
    start = time.perf_counter()
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace') or result.stdout.decode(errors='replace'))
    if verbose:
        sys.stderr.write(result.stderr.decode(errors='replace'))
    return (time.perf_counter() - start) * 1000


def same_file(a, b):
    """Whether writing resolved path a would write b: the same path, or one file under two names."""
    if a == b:
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def check_destinations(destinations, inputs):
    """Reject an output that aliases an input or another output, before anything is written."""
    if any(same_file(path, source) for path in destinations for source in inputs):
        raise RuntimeError('an output would overwrite an input')
    if any(same_file(a, b) for i, a in enumerate(destinations) for b in destinations[i + 1:]):
        raise RuntimeError('output, C output and stats must use different paths')


def compact(args):
    source = args.source.resolve(strict=True)
    output = args.output.resolve()
    optimizer = shutil.which('wasm-opt')
    if not optimizer:
        raise RuntimeError('compact requires wasm-opt from Binaryen')
    check_destinations([output], [source, Path(optimizer).resolve()])
    with source.open('rb') as stream:
        if stream.read(8) != b'\0asm\x01\0\0\0':
            raise RuntimeError('compact expects a WebAssembly module')
    # The remove-unused-brs pass regressed sorting and sieve in the packaged Wasmtime examples.
    passes = ['--skip-pass', 'remove-unused-brs', '-O1', '--code-folding', '--reorder-functions']
    if args.profile == 'size':
        passes = ['-Oz']
    features = ['--enable-bulk-memory', '--enable-multivalue', '--enable-sign-ext',
                '--enable-simd', '--enable-nontrapping-float-to-int', '--enable-memory64']
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.goose-compact-', dir=output.parent) as directory:
        artifact = Path(directory) / 'compact.wasm'
        elapsed = invoke([optimizer, *features, *passes, source, '-o', artifact], args.verbose)
        original_bytes = source.stat().st_size
        if artifact.stat().st_size >= original_bytes:
            shutil.copyfile(source, artifact)
        final_bytes = artifact.stat().st_size
        os.replace(artifact, output)
    print(f'{output} ({original_bytes:,} → {final_bytes:,} bytes, {elapsed / 1000:.2f} s)')


# Generated C marks where the runtime unit ends and program functions begin.
RUNTIME_END = '\n#else /* program units */\n'
FUNCTION_SLICE = '\n#if G_IN_'
# Automatic splitting: one program unit per this many bytes of emitted program
# functions, at most one per CPU. Each unit also parses the shared prelude.
UNIT_BYTES = 2 << 20


def native_layout(text):
    """The runtime unit's source, and the bytes of program functions, in C
    from a compiler that marks them (native/units.h); None from an older one."""
    end, first = text.find(RUNTIME_END), text.find(FUNCTION_SLICE)
    if end < 0 or first < 0:
        return None
    return text[:end + 1] + '#endif\n', len(text) - first


def jobs_value(text):
    if text == 'auto':
        return None
    value = int(text)
    if not 1 <= value <= 840:
        raise argparse.ArgumentTypeError('jobs must be auto or 1 to 840')
    return value


def available_cpus():
    # process_cpu_count respects affinity, but is new in Python 3.13.
    return getattr(os, 'process_cpu_count', os.cpu_count)() or 1


def native_units(jobs, function_bytes):
    if jobs:
        return jobs
    return max(1, min(available_cpus(), function_bytes // UNIT_BYTES))


def supports_c_split(compiler):
    try:
        res = subprocess.run([str(compiler), '--help'], stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        return res.returncode == 0 and b'--c-split-dir' in res.stdout
    except OSError:
        return False


def compile_native_split(args, cc, split_dir, artifact, stage, report):
    """Compile content-addressed split C units with per-unit .o caching and lld."""
    flags = ['-std=gnu11', args.optimization, '-fno-strict-aliasing', '-ffp-contract=off']
    includes = [item for path in args.c_include_dir for item in ('-I', str(path.resolve()))]
    lld = ['-fuse-ld=lld'] if sys.platform == 'linux' and shutil.which('ld.lld') and Path(cc).name != 'tcc' else []
    version = subprocess.run([cc, '--version'], capture_output=True).stdout.decode(errors='replace')
    cc_identity = json.dumps([str(Path(cc).resolve()), digest(cc), version, flags, includes]).encode()
    obj_cache = None if args.no_cache else ((args.cache_dir / 'c-obj') if args.cache_dir else (args.build_dir / 'cache' / 'c-obj')).resolve()

    unit_names = [line.strip() for line in (split_dir / 'manifest.txt').read_text().splitlines() if line.strip()]
    started = time.perf_counter()
    link_objects = []
    compile_jobs = []
    hits = 0
    for uname in unit_names:
        upath = split_dir / uname
        raw = upath.read_bytes()
        h = hashlib.sha256()
        h.update(b'GOOSEW_SPLIT_OBJ_V1\n')
        h.update(cc_identity)
        h.update(b'\n')
        h.update(raw)
        key = h.hexdigest()
        cached = (obj_cache / f'{key}.o') if obj_cache is not None else None
        if cached is not None and cached.is_file():
            link_objects.append(cached)
            hits += 1
        else:
            out_o = stage / f'{uname}.o'
            link_objects.append(out_o)
            compile_jobs.append(([cc, *flags, '-c', upath, '-o', out_o, *includes], out_o, cached))

    workers = args.jobs or available_cpus()
    if compile_jobs:
        with ThreadPoolExecutor(min(len(compile_jobs), workers)) as pool:
            list(pool.map(lambda item: invoke(item[0], args.verbose), compile_jobs))
        if obj_cache is not None:
            obj_cache.mkdir(parents=True, exist_ok=True)
            for _, out_o, cached in compile_jobs:
                pending = cached.with_name(f'.{cached.name}.{os.getpid()}.tmp')
                shutil.copyfile(out_o, pending)
                os.replace(pending, cached)
    compiled = (time.perf_counter() - started) * 1000
    tail = [*args.c_source, '-lm', '-ldl', '-pthread', '-o', artifact, *includes]
    linked = invoke([cc, *flags, *lld, '-rdynamic', *link_objects, *tail], args.verbose)
    report.update(native_units=max(1, len(unit_names) - 1), split_mode='c-obj',
                  c_obj_hits=hits, c_obj_misses=len(compile_jobs),
                  runtime_unit='cached' if (unit_names and hits > 0) else 'compiled',
                  cc_compile_ms=compiled, cc_link_ms=linked)
    return compiled + linked


def runtime_key(cc, flags, source):
    """Names a runtime object by its source text, flags and C compiler."""
    version = subprocess.run([cc, '--version'], capture_output=True).stdout.decode(errors='replace')
    identity = [source, str(Path(cc).resolve()), digest(cc), version, flags]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def compile_native(args, cc, generated, text, artifact, stage, report, sidecars):
    """Compile native C as one translation unit (--jobs 1, or C without unit
    marks), or as program units beside the runtime unit, concurrently. The
    runtime object is cached under the build directory unless --no-cache."""
    flags = ['-std=gnu11', args.optimization, '-fno-strict-aliasing', '-ffp-contract=off']
    includes = [item for path in args.c_include_dir for item in ('-I', str(path.resolve()))]
    package_objects, libraries = [], []
    package_ms = 0.0
    for package in sidecars:
        extra = [*(f"-I{p}" for p in package["c_include"]), "-I", str(ROOT / "native/runtime"), *(f"-D{d}" for d in package["c_defines"]),
                 *package["c_flags_cc"]]
        for src in package["c_sources"]:
            obj = stage / f"package-{len(package_objects)}.o"
            package_ms += invoke([cc, *flags, *extra, "-c", src, "-o", obj], args.verbose)
            package_objects.append(obj)
        libraries.extend(f"-l{lib}" for lib in package["c_libs"])
    lld = ['-fuse-ld=lld'] if sys.platform == 'linux' and shutil.which('ld.lld') and Path(cc).name != 'tcc' else []
    tail = [*args.c_source, *package_objects, *libraries, '-lm', '-ldl', '-pthread', '-o', artifact, *includes]
    layout = None if args.jobs == 1 else native_layout(text)
    units = native_units(args.jobs, layout[1]) if layout else 1
    # Without a cache, one program unit beside the runtime unit only adds work.
    if layout is None or units == 1 and args.no_cache and not args.jobs:
        report.update(native_units=1, runtime_unit='embedded')
        return package_ms + invoke([cc, *flags, *lld, '-rdynamic', generated, *tail], args.verbose)
    runtime, function_bytes = layout
    started = time.perf_counter()
    objects = [stage / f'unit{unit}.o' for unit in range(units)]
    commands = [[cc, *flags, f'-DG_UNITS={units}', f'-DG_UNIT={unit}', '-c', generated, '-o', objects[unit], *includes]
                for unit in range(units)]
    runtime_c, runtime_o, cached = stage / 'runtime.c', stage / 'runtime.o', None
    if not args.no_cache:
        cache = (args.cache_dir or args.build_dir / 'cache' / 'native-runtime').resolve()
        cached = cache / (runtime_key(cc, flags, runtime) + '.o')
    hit = cached is not None and cached.is_file()
    if not hit:
        runtime_c.write_text(runtime)
        commands.append([cc, *flags, '-DG_RUNTIME_UNIT', '-c', runtime_c, '-o', runtime_o])
    with ThreadPoolExecutor(min(len(commands), available_cpus())) as pool:
        list(pool.map(lambda argv: invoke(argv, args.verbose), commands))
    if hit:
        runtime_o = cached
    elif cached is not None:
        cached.parent.mkdir(parents=True, exist_ok=True)
        pending = cached.with_name(f'.{cached.name}.{os.getpid()}.tmp')
        shutil.copyfile(runtime_o, pending)
        os.replace(pending, cached)
    compiled = (time.perf_counter() - started) * 1000
    linked = invoke([cc, *flags, *lld, '-rdynamic', runtime_o, *objects, *tail], args.verbose)
    report.update(native_units=units, native_function_bytes=function_bytes,
                  runtime_unit='cached' if hit else 'compiled', cc_compile_ms=compiled, cc_link_ms=linked)
    return package_ms + compiled + linked


def build(args):
    started = time.perf_counter()
    source = args.source.resolve(strict=True)
    compiler = Path(args.goose or args.build_dir / 'bin/goosew').resolve(strict=True)
    output = args.output.resolve()
    library = args.stdlib or compiler.parent / 'stdlib'
    protected = {source, compiler, *(p.resolve() for p in args.c_source), *(p.resolve() for p in args.include)}
    sidecars = []
    if args.build_file:
        from build_sidecar import bind_libraries, settings
        if args.backend != "native":
            raise ValueError("--build-file requires the native backend")
        for path in args.build_file:
            package = settings(path.resolve(strict=True))
            protected.update([path.resolve(), *package["c_sources"], *package["c_headers"]])
            sidecars.append(package)
    destinations = [output, *(p.resolve() for p in (args.emit_c, args.stats) if p)]
    check_destinations(destinations, protected)
    if args.backend == 'direct':
        if output.suffix != '.wasm':
            raise RuntimeError('direct output must end in .wasm')
        if args.c_source or args.include or args.c_include_dir or args.emit_c:
            raise RuntimeError('C inputs require the native backend')
    if args.wasm_bundled_host and args.backend != 'direct':
        raise RuntimeError('--wasm-bundled-host requires the direct backend')
    if not 1 <= args.initial_pages <= args.maximum_pages <= 32768:
        raise RuntimeError('memory pages require 1 <= initial <= maximum <= 32768')
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {'schema': 'goose-build-v3', 'implementation': 'goose', 'backend': args.backend,
              'compiler': str(compiler), 'compiler_sha256': digest(compiler), 'source': str(source),
              'source_sha256': digest(source), 'output': str(output), 'optimization': args.optimization,
              'cache': 'disabled', 'frontend_ms': 0.0, 'cc_ms': 0.0}
    with tempfile.TemporaryDirectory(prefix='.goose-build-', dir=output.parent) as directory:
        stage = Path(directory)
        generated = stage / 'program.c'
        artifact = stage / 'program.wasm'
        target = 'wasm-direct'
        if args.backend == 'native':
            target = 'native'
            artifact = generated
        deps, stats = stage / 'dependencies.json', stage / 'stats.json'
        split_dir = None
        if (args.backend == 'native' and args.c_split and args.jobs != 1 and not args.emit_c
                and not args.include and not sidecars and supports_c_split(compiler)):
            split_dir = stage / 'units'
        command = [compiler, source, '--target', target, '--stdlib', library, args.optimization,
                   '-o', artifact, '--wasm-deps', deps, '--wasm-stats', stats,
                   '--wasm-initial-pages', str(args.initial_pages), '--wasm-max-pages', str(args.maximum_pages)]
        if split_dir is not None:
            command += ['--c-split-dir', str(split_dir)]
        if args.wasm_bundled_host:
            command.append('--wasm-bundled-host')
        if args.debug:
            command.append('--debug')
        report['frontend_ms'] = invoke(command, args.verbose)
        # Every file in the dependency manifest is an input, imported sources
        # included; only the trailing build record names no file.
        for entry in json.loads(deps.read_text()):
            if entry.get('path'):
                protected.add(Path(entry['path']).resolve())
        check_destinations(destinations, protected)
        report['backend_stats'] = json.loads(stats.read_text())
        if report['backend_stats'].get('implementation') not in ('goose', 'gosling'):
            raise RuntimeError('installed compiler is outdated; run scripts/bootstrap.py')
        if args.backend == 'direct':
            if artifact.read_bytes()[:8] != b'\0asm\x01\0\0\0':
                raise RuntimeError('compiler did not emit WebAssembly')
        else:
            cc = shutil.which(args.cc or os.environ.get('CC', 'gcc'))
            if not cc:
                raise RuntimeError('native C compiler not found')
            if split_dir is not None and (split_dir / 'manifest.txt').is_file():
                artifact = stage / 'program'
                report['cc_ms'] = compile_native_split(args, cc, split_dir, artifact, stage, report)
                report.update(cc=str(Path(cc).resolve()), cc_sha256=digest(cc))
            else:
                text = generated.read_text()
                if sidecars:
                    text = bind_libraries(text, sidecars)
                    generated.write_text(text)
                headers = [*args.include, *(h for package in sidecars for h in package["c_headers"])]
                if headers:
                    names = [h.resolve().as_posix() for h in headers]
                    if any(any(char in name for char in ('"', '\r', '\n')) for name in names):
                        raise ValueError("a C header path contains a quote or newline")
                    includes = ''.join(f'#include "{name}"\n' for name in names)
                    marker = '/* GOOSE_C_HEADERS */'
                    if marker in text:
                        text = text.replace(marker, '#define GOOSE_C_HEADERS 1\n' + includes, 1)
                    elif any(package["c_headers"] for package in sidecars):
                        raise ValueError("C header sidecars require a compiler with package header support")
                    else:
                        text = includes + text
                    generated.write_text(text)
                artifact = stage / 'program'
                report['cc_ms'] = compile_native(args, cc, generated, text, artifact, stage, report, sidecars)
                report.update(cc=str(Path(cc).resolve()), cc_sha256=digest(cc))
                if args.emit_c:
                    args.emit_c.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(generated, args.emit_c)
        report.update(output_bytes=artifact.stat().st_size, output_sha256=digest(artifact))
        if args.backend == 'direct':
            report['module_sha256'] = report['output_sha256']
        os.replace(artifact, output)
    report['total_ms'] = (time.perf_counter() - started) * 1000
    if args.stats:
        args.stats.parent.mkdir(parents=True, exist_ok=True)
        args.stats.write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('version')
    pack = commands.add_parser('compact', help='optimize an emitted Goose Wasm module for distribution')
    pack.add_argument('source', type=Path)
    pack.add_argument('-o', '--output', type=Path, required=True)
    pack.add_argument('--profile', choices=('balanced', 'size'), default='balanced',
                      help='balanced folds branches and shortens calls (default). size uses Binaryen -Oz')
    pack.add_argument('--verbose', '-v', action='store_true')
    command = commands.add_parser('build')
    command.add_argument('source', type=Path)
    command.add_argument('-o', '--output', type=Path, required=True)
    command.add_argument('--backend', choices=('direct', 'native'), default='direct')
    command.add_argument('--build-dir', type=Path, default=ROOT / 'build')
    command.add_argument('--goose', type=Path)
    command.add_argument('--stdlib', type=Path)
    command.add_argument('--cc')
    command.add_argument('--debug', action='store_true')
    command.add_argument('--wasm-bundled-host', action='store_true',
                         help='build for the bundled Wasm host contracts')
    command.add_argument('--no-cache', action='store_true', help='all current builds compile from source')
    command.add_argument('--jobs', type=jobs_value, default=None, metavar='N|auto',
                         help='native C compiles as N program units in parallel with the runtime unit; '
                              '1 compiles one translation unit with the runtime embedded (default: auto, '
                              'by program size and CPUs)')
    command.add_argument('--cache-dir', type=Path, help='runtime objects (default: BUILD_DIR/cache/native-runtime)')
    command.add_argument('--c-split', action='store_true',
                         help='emit content-addressed split C units with per-unit .o caching')
    command.add_argument('--initial-pages', type=int, default=16)
    command.add_argument('--maximum-pages', type=int, default=256)
    levels = command.add_mutually_exclusive_group()
    for flag in ('-O0', '-O1', '-O2'):
        levels.add_argument(flag, dest='optimization', action='store_const', const=flag)
    command.set_defaults(optimization='-O2')
    for name in ('c-source', 'c-include-dir', 'include'):
        command.add_argument('--' + name, type=Path, action='append', default=[])
    command.add_argument('--build-file', type=Path, action='append', default=[], help='compile and link the C inputs of a Goose .build sidecar (repeatable)')
    command.add_argument('--emit-c', type=Path)
    command.add_argument('--stats', type=Path)
    command.add_argument('--json', action='store_true')
    command.add_argument('--verbose', '-v', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'version':
            print((ROOT / 'toolchain.json').read_text(), end='')
            return 0
        if args.command == 'compact':
            compact(args)
            return 0
        report = build(args)
        if args.json:
            print(json.dumps(report))
        else:
            print(str(args.output) + ' (' + str(report['output_bytes']) + ' bytes)')
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print('goose-wasm: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
