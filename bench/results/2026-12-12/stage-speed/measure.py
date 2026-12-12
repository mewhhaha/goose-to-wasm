"""Paired full compiler builds on Linux x86-64. No compiler or engine cache."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'selfhost/wasm-jobs'))
from build import build

PIN = '0eed9a5485db7a77426656537a6be75a01aea4b2'
SHA = '1f45aab3362310512cc628721e4c14bee0eb7e39e53bbdac0902d2302abe3115'
FLAGS = ['selfhost/main.goose', '--stdlib', 'stdlib', '--wasm-memory64',
         '--wasm-max-pages', '4194304', '-O2']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def busy():
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return (sum(ticks) - ticks[3] - ticks[4]) / os.sysconf('SC_CLK_TCK')


def instructions():
    # User-mode retired instructions on this thread and its future children.
    attr = ctypes.create_string_buffer(128)
    struct.pack_into('IIQQQQQ', attr, 0, 0, 128, 1, 0, 0, 0, 2 | 32 | 64)
    fd = ctypes.CDLL(None, use_errno=True).syscall(298, ctypes.byref(attr), 0, -1, -1, 0)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'perf_event_open')
    return fd


def trial(cmd, jobs, worker, directory, source, reference):
    stats, output = directory / 'stats.json', directory / 'result.wasm'
    stats.unlink(missing_ok=True)
    output.unlink(missing_ok=True)
    command = cmd + FLAGS + ['--jobs', str(jobs), '--wasm-stats', stats, '-o', output]
    background = busy()
    fd = instructions()
    start = time.monotonic()
    with subprocess.Popen(command, cwd=source, stdin=subprocess.DEVNULL) as proc:
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    count, = struct.unpack('Q', os.read(fd, 8))
    os.close(fd)
    cpu = usage.ru_utime + usage.ru_stime
    background = (busy() - background - cpu) / wall
    if proc.returncode or output.read_bytes() != reference:
        raise RuntimeError(f'Failed build or differing bytes for {cmd}')
    data = json.loads(stats.read_text())
    if bool(data.get('worker_used')) != worker:
        raise RuntimeError('Unexpected worker selection')
    return dict(wall=wall, cpu=cpu, other_cpus=background, instructions=count,
                rss_kib=usage.ru_maxrss, worker=worker,
                **{k: v for k, v in data.items() if k.endswith('_ns')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'candidate', 'runner', 'directory'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--pairs', type=int, default=6)
    parser.add_argument('--modes', nargs='+', default=['serial', 'worker', 'native', 'v8'])
    parser.add_argument('--matched', action='store_true',
                        help='repeat pairs if other work uses over 9 CPUs or differs by over 1 CPU')
    args = parser.parse_args()
    os.environ['GOOSEW_DAEMON'] = '0'
    d = args.directory
    source = d / 'frozen'
    source.mkdir(parents=True)
    with subprocess.Popen(['git', 'archive', PIN, 'selfhost/*.goose', 'native', 'stdlib'],
                          stdout=subprocess.PIPE, cwd=ROOT) as archive:
        subprocess.run(['tar', 'xf', '-'], stdin=archive.stdout, cwd=source, check=True)
        if archive.wait():
            raise RuntimeError('git archive')
    programs = {}
    files = {'runner': args.runner}
    for key, tree, native in [('before', source, args.baseline), ('after', ROOT, args.candidate)]:
        guest = d / f'{key}.wasm'
        subprocess.run([args.baseline, *FLAGS, '-o', guest], cwd=tree, check=True)
        host = [args.runner, '--memory-limit-mib', '262144', '--threads', '8']
        files[key] = native
        files[guest.name] = guest
        programs[key] = {'serial': (host + [guest, '--'], 1, False),
                         'native': ([native], 8, False), 'single': ([native], 1, False)}
        for mode in ('worker', 'v8'):
            if mode not in args.modes:
                continue
            path = d / f'{key}-{mode}.wasm'
            build(args.baseline, path, mode == 'v8', source=tree)
            files[path.name] = path
            runner = ['node', ROOT / 'scripts/run_wasm.mjs', '--threads', '8'] if mode == 'v8' else host
            programs[key][mode] = (runner + [path, '--'], 2, True)
    if digest(files['before.wasm']) != SHA:
        raise RuntimeError('Incorrect frozen input or bootstrap')
    reference = files['before.wasm'].read_bytes()
    result = {'pin': PIN, 'sha256': {k: digest(v) for k, v in files.items()}, 'pairs': []}
    for i in range(args.pairs):
        modes = args.modes[i % len(args.modes):] + args.modes[:i % len(args.modes)]
        for mode in modes:
            for attempt in range(1, 4):
                pair = {'mode': mode, 'round': i + 1}
                for key in list(programs)[::1 if i % 2 == 0 else -1]:
                    r = trial(*programs[key][mode], d, source, reference)
                    print(i + 1, mode, key, *(round(r[k], 3) for k in ('wall', 'cpu', 'other_cpus')),
                          r['instructions'], flush=True)
                    pair[key] = r
                a, b = pair['before']['other_cpus'], pair['after']['other_cpus']
                accept = not args.matched or (max(a, b) <= 9 and abs(a - b) <= 1)
                result.setdefault('pairs' if accept else 'excluded', []).append(pair)
                (d / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
                if accept:
                    break
                print('Excluded for load', mode, attempt, flush=True)



if __name__ == '__main__':
    main()
