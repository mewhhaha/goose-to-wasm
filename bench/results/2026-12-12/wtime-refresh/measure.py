"""Measure fresh-process Goose compiler builds on Linux x86-64."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'stage-speed'))
from measure import FLAGS, busy, digest, instructions

SOURCE = 'aeb051c4d6aace8fea3663910425b069433c6cba'
WASM = '27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c'
ELF = '7651dd93a2895569d333fc581d4c7bb97331b05ac5e55c6b8ad33b6a09bcc9aa'
LIB = 'libgoose_wtime_aot.so'


def pressure():
    return int(Path('/proc/pressure/cpu').read_text().splitlines()[0].split('total=')[1]) / 1e6


def sample():
    start, cpu, stalled = time.monotonic(), busy(), pressure()
    time.sleep(1)
    elapsed = time.monotonic() - start
    return (busy() - cpu) / elapsed, (pressure() - stalled) / elapsed


def trial(root, key, report):
    env = dict(os.environ, GOOSEW_DAEMON='0')
    for var in ['WTIME_AOT_BIN', 'GOOSEW_WTIME_AOT_LIB', 'WTIME_AOT_TIMINGS']:
        env.pop(var, None)
    worker = key.startswith('host-')
    cmd = [root / 'goosew']
    extra = []
    if worker:
        host = key[5:]
        cmd = [root / ('new/cold' if host == 'cold' else host + '/runner'),
               '--memory-limit-mib', '262144', '--threads', '8', root / 'worker.wasm', '--']
        extra = ['--wasm-stats', root / 'stats.json']
    elif key != 'direct':
        extra = ['--target', 'aot-x64']
        if key == 'cli':
            env['WTIME_AOT_BIN'] = str(root / 'wtime-aot')
        else:
            lib = root / key / LIB
            if key in ['short', 'single']:
                lib = root / 'variants/libprobe.so'
                env['BENCH_MODE'] = key
            env['GOOSEW_WTIME_AOT_LIB'] = str(lib)
            report['sha256'][str(lib.relative_to(root))] = digest(lib)
            env['PATH'] = '/usr/bin:/bin'  # no wtime-aot CLI fallback
    for p in (cmd[0], root / 'worker.wasm' if worker else root / 'goosew'):
        report['sha256'][str(p.relative_to(root))] = digest(p)
    out = root / ('output-' + key)
    out.unlink(missing_ok=True)
    (root / 'stats.json').unlink(missing_ok=True)
    cmd += FLAGS + ['--jobs', '2' if worker else '8', *extra, '-o', out]
    cpu = busy()
    fd = instructions()
    start = time.monotonic()
    with subprocess.Popen(cmd, cwd=root / 'frozen', env=env, stdin=subprocess.DEVNULL) as p:
        _, code, usage = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(code)
    wall = time.monotonic() - start
    used = usage.ru_utime + usage.ru_stime
    background = (busy() - cpu - used) / wall
    count, = struct.unpack('Q', os.read(fd, 8))
    os.close(fd)
    if p.returncode or (worker and not json.loads((root / 'stats.json').read_text())['worker_used']):
        raise RuntimeError(key)
    expected = WASM if worker or key == 'direct' else ELF
    if key == 'short':
        expected = '6fab04995d77ae9e96f826a5f13a56b2de1536a331bd4c6c28ed196e3a93e9b1'
    if digest(out) != expected:
        raise RuntimeError((key, digest(out), expected))
    return dict(mode=key, wall=wall, cpu=used, instructions=count, other_cpus=background,
                rss_kib=usage.ru_maxrss, output=expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('rounds', type=int)
    parser.add_argument('cases', nargs='+')
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument('--idle', action='store_true')
    gate.add_argument('--light', action='store_true', help='allow up to half of the 16 CPUs busy')
    gate.add_argument('--matched', action='store_true', help='match the load in the upstream reference')
    args = parser.parse_args()
    root = args.root.resolve()
    data = dict(source=SOURCE, idle=args.idle, sha256={}, runs=[], excluded=[])
    data['affinity'] = sorted(os.sched_getaffinity(0))
    gated = args.idle or args.light
    if gated:
        data['cpu_limit'] = cpu_limit = 3.5 if args.idle else 8
        data['pressure_limit'] = pressure_limit = 0.03 if args.idle else 0.06
    if args.matched:
        reference = json.loads((HERE.parent / 'selfhost-speed/matched.json').read_text())
        data['background_target'] = target = reference['background_target']
        data['margin'] = margin = reference['margin']
    if 'cli' in args.cases:
        data['sha256']['wtime-aot'] = digest(root / 'wtime-aot')
    for i in range(args.rounds):
        j = i // 2 % len(args.cases)
        order = args.cases[j:] + args.cases[:j]
        for key in order[::-1] if i % 2 else order:
            while True:
                if gated or args.matched:
                    pre, stalled = sample()
                    if gated and (pre > cpu_limit or stalled > pressure_limit):
                        continue
                    if args.matched and abs(pre - target) > 3:
                        continue
                row = dict(round=i + 1, **trial(root, key, data))
                if gated or args.matched:
                    row.update(pre_cpus=pre, pre_pressure=stalled)
                ok = not gated or row['other_cpus'] <= cpu_limit
                if args.matched:
                    ok = abs(row['other_cpus'] - target) <= margin
                data['runs' if ok else 'excluded'].append(row)
                args.output.write_text(json.dumps(data, indent=2) + '\n')
                print(i + 1, key, *(round(row[k], 3) for k in ('wall', 'cpu', 'other_cpus')),
                      row['instructions'], 'ok' if ok else 'load', flush=True)
                if ok:
                    break


if __name__ == '__main__':
    main()
