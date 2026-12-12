"""Time one full build in its own Python process on Linux, from the frozen source root."""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time


def busy():
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return (sum(ticks) - ticks[3] - ticks[4]) / os.sysconf('SC_CLK_TCK')


def main(mode, number):
    root = Path.cwd().parent
    out = root / mode
    out.unlink(missing_ok=True)
    source = 'selfhost/main.goose'
    common = ['--stdlib', 'stdlib', '-O2']
    wasm = ['goosew', source, *common, '--jobs', '8', '--wasm-memory64', '--wasm-max-pages', '4194304']
    cmd = {
        'upstream': [os.environ['U'] + '/goose', 'build', source, '--cc', 'clang', *common],
        'direct': wasm,
        'aot': wasm + ['--target', 'aot-x64'],
    }[mode]
    load = os.getloadavg()[0]
    start_busy = busy()
    start = time.perf_counter()
    subprocess.run(cmd + ['-o', out], check=True, stdin=subprocess.DEVNULL)
    wall = time.perf_counter() - start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = usage.ru_utime + usage.ru_stime
    stats = dict(mode=mode, round=int(number), wall=wall, cpu=cpu, loadavg_start=load,
                 other_cpus=(busy() - start_busy - cpu) / wall, rss_kib=usage.ru_maxrss,
                 bytes=out.stat().st_size, sha256=sha256(out.read_bytes()).hexdigest())
    print(stats, flush=True)
    (root / f'{mode}-{number}.json').write_text(json.dumps(stats, indent=2) + '\n')


if __name__ == '__main__':
    main(*sys.argv[1:])
