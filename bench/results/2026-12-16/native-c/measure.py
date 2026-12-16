"""Measure the eight README builds and check their output on Linux x86-64."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
PROGRAMS = 'squares sieve sudoku vm life tour maze sorting'.split()
FLAGS = ['-std=gnu11', '-O2', '-fno-strict-aliasing', '-ffp-contract=off']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def counter():
    # PERF_COUNT_HW_INSTRUCTIONS, inherited by children, enabled on exec.
    # Exclude the harness, kernel and hypervisor.
    attr = ctypes.create_string_buffer(128)
    struct.pack_into('IIQQQQQ', attr, 0, 0, 128, 1, 0, 0, 0, 1 | 2 | 32 | 64 | 4096)
    fd = ctypes.CDLL(None, use_errno=True).syscall(298, ctypes.byref(attr), 0, -1, -1, 0)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'perf_event_open')
    return fd


def timed(command, stdout, stderr):
    fd = counter()
    try:
        start = time.perf_counter_ns()
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr) as proc:
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        elapsed = time.perf_counter_ns() - start
        if proc.returncode:
            stderr.seek(0)
            raise RuntimeError(f'{command} failed\n{stderr.read().decode(errors="replace")}')
        count, = struct.unpack('Q', os.read(fd, 8))
        return dict(wall_us=round(elapsed / 1000),
                    cpu_us=round((usage.ru_utime + usage.ru_stime) * 1e6), instructions=count)
    finally:
        os.close(fd)


def measure(args, work):
    os.sched_setaffinity(0, {args.cpu})
    os.environ.update(GOOSEW_DAEMON='0', GOOSE_CC='clang', GOOSE_HOME=str(work / 'home'))
    clang = Path(shutil.which('clang'))
    up = args.upstream / 'goose'
    compilers = dict(before=args.before, after=args.after)
    tools = dict(**compilers, upstream=up, clang=clang, aot=args.aot)
    info = dict(host=platform.platform(), cpu=args.cpu, rounds=args.rounds, load_start=os.getloadavg(),
                clang=subprocess.check_output([clang, '--version'], text=True).splitlines()[0],
                upstream=subprocess.check_output([up, '--version'], text=True).strip(),
                tools={k: digest(v) for k, v in tools.items()}, examples={})
    runtime = {}
    for key, compiler in compilers.items():
        src = work / (key + '_runtime.c')
        runtime[key] = src.with_suffix('.o')
        subprocess.run([compiler, '--emit-runtime', src], check=True)
        subprocess.run([clang, *FLAGS, '-c', src, '-o', runtime[key]], check=True)
    lib = ROOT / 'stdlib'
    info['stdlib'] = {key: {p.name: digest(p) for p in sorted(folder.glob('*.goose'))}
                      for key, folder in [('goosew', lib), ('upstream', args.upstream / 'stdlib')]}
    for name in PROGRAMS:
        src = ROOT / 'examples' / (name + '.goose')
        expected = ROOT / 'examples/expected' / (name + '.out')
        row = dict(source=digest(src), expected=digest(expected), builds={}, runs={}, c_bytes={})
        info['examples'][name] = row
        wasm = work / 'module.wasm'
        emit = [args.after, src, '--stdlib', lib, '--target', 'wasm-direct', '-O2', '-o', wasm]
        commands = {
            'wasm': [emit],
            'aot': [emit, [args.aot, wasm, '--backend', 'x64', '-o', work / 'aot']],
            'upstream': [[up, 'build', src, '--cc', 'clang', '-O2', '--stdlib',
                          args.upstream / 'stdlib', '-o', work / 'upstream']],
        }
        for key, compiler in compilers.items():
            c = work / (key + '.c')
            commands[key] = [
                [compiler, src, '--stdlib', lib, '--target', 'c', '-O2', '-o', c],
                [clang, *FLAGS, '-DG_UNITS=1', '-DG_UNIT=0', c, runtime[key],
                 '-lm', '-ldl', '-pthread', '-o', work / key],
            ]
        if name == PROGRAMS[0]:
            subprocess.run(commands['upstream'][0], check=True)
        order = list(commands)
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
            for i in range(args.rounds):
                for key in order[::1 if i % 2 == 0 else -1]:
                    sample = []
                    for cmd in commands[key]:
                        cmd[-1].unlink(missing_ok=True)
                        sample.append(timed(cmd, subprocess.DEVNULL, errors))
                    row['builds'].setdefault(key, []).append(sample)
                    if key in compilers:
                        row['c_bytes'][key] = commands[key][0][-1].stat().st_size
                    if key == 'wasm':
                        if digest(wasm) != row.setdefault('wasm', digest(wasm)):
                            raise ValueError(f'{name} changed Wasm')
                        continue
                    if key == 'aot' and digest(wasm) != row['wasm']:
                        raise ValueError(f'{name} different Wasm for AOT')
                    output.seek(0)
                    output.truncate()
                    run = timed([work / key], output, errors)
                    output.seek(0)
                    if output.read() != expected.read_bytes():
                        raise ValueError(f'{name} {key} output mismatch')
                    row['runs'].setdefault(key, []).append(run)
        print(name, row['c_bytes'], flush=True)
    # The compilers themselves use the modified C helpers. Compile identical
    # sources to Wasm to exercise them without timing another Clang invocation.
    info['selfhost'] = {'runs': {'before': [], 'after': []}}
    with tempfile.TemporaryFile() as errors:
        for i in range(args.rounds):
            for key in list(compilers)[::1 if i % 2 == 0 else -1]:
                wasm.unlink(missing_ok=True)
                cmd = [compilers[key], ROOT / 'selfhost/main.goose', '--stdlib', lib,
                       '--jobs', '1', '--target', 'wasm-direct', '--wasm-memory64',
                       '--wasm-max-pages', '4194304', '-O2', '-o', wasm]
                info['selfhost']['runs'][key].append(timed(cmd, subprocess.DEVNULL, errors))
                if digest(wasm) != info['selfhost'].setdefault('wasm', digest(wasm)):
                    raise ValueError(f'{key} changed selfhost Wasm')
    info['load_end'] = os.getloadavg()
    args.output.write_text(json.dumps(info, indent=1) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['before', 'after', 'upstream', 'aot', 'output']:
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--cpu', type=int, default=7)
    parser.add_argument('--rounds', type=int, default=6)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as directory:
        measure(options, Path(directory))
