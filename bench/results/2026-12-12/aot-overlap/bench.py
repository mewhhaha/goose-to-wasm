"""Fresh Linux x64 -O2 builds. All timing includes launching the compiler."""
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

ELF = '7651dd93a2895569d333fc581d4c7bb97331b05ac5e55c6b8ad33b6a09bcc9aa'
LIB = 'libgoose_wtime_aot.so'


def trial(root, key):
    exe = root / ('stock' if key == 'stock' else 'overlap')
    lib = root / ('stock.so' if key == 'stock' else 'ffi/target/release/' + LIB)
    mode = key.rstrip('1234')
    env = dict(os.environ, GOOSEW_DAEMON='0', GOOSEW_WTIME_AOT_LIB=str(lib),
               GOOSE_PROBE=mode, PROBE_TRACE='1', PROBE_CHECK_JOBS=key[len(mode):] or '2')
    for var in ['WTIME_AOT_BIN', 'WTIME_AOT_TIMINGS']:
        env.pop(var, None)
    out = root / 'build.elf'
    out.unlink(missing_ok=True)
    cmd = [exe, *FLAGS, '--jobs', '8', '--target', 'aot-x64', '-o', out]
    with (root / 'stderr').open('wb') as log:
        fd = instructions()
        before = busy()
        start = time.monotonic()
        with subprocess.Popen(cmd, cwd=root / 'frozen', env=env, stdin=subprocess.DEVNULL, stderr=log) as p:
            _, status, usage = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - start
        cpu = usage.ru_utime + usage.ru_stime
        other = (busy() - before - cpu) / wall
        count, = struct.unpack('Q', os.read(fd, 8))
        os.close(fd)
    log = (root / 'stderr').read_text()
    if p.returncode or digest(out) != ELF:
        raise RuntimeError(key, p.returncode, log)
    trace = {}
    for line in log.splitlines():
        if line.startswith('probe '):
            _, stage, value = line.split()
            trace[stage] = float(value)
    if mode in ('overlap', 'both') and 'used' not in trace:
        trace['fallback'] = True
    if mode in ('stream', 'both') and not trace.get('decoded'):
        raise RuntimeError('no handoff', key, log)
    return dict(mode=key, wall=wall, cpu=cpu, other_cpus=other, instructions=count,
                maxrss_kib=usage.ru_maxrss, trace_ms=trace)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('name')
    parser.add_argument('rounds', type=int)
    parser.add_argument('modes', nargs='+')
    args = parser.parse_args()
    root = args.root.resolve()
    data = dict(source='aeb051c4d6aace8fea3663910425b069433c6cba', elf=ELF,
                sha256={k: digest(root / k) for k in ['stock','stock.so','overlap','ffi/target/release/'+LIB]
                        if (root / k).is_file()}, runs=[])
    for i in range(args.rounds):
        j = i // 2 % len(args.modes)
        order = args.modes[j:] + args.modes[:j]
        for mode in order[::-1] if i % 2 else order:
            row = dict(round=i+1, **trial(root, mode))
            print(i+1, mode, *(round(row[k], 3) for k in ('wall', 'cpu', 'other_cpus')),
                  row['instructions'], row['trace_ms'], flush=True)
            data['runs'].append(row)
            (root / (args.name + '.json')).write_text(json.dumps(data, indent=2)+'\n')
