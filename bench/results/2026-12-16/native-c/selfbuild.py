"""Rebuild the frozen compiler with the PR's default Clang driver on Linux."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess as sp
import tempfile

from driver import ROOT, digest, native, objects

SOURCE = 'aeb051c4d6aace8fea3663910425b069433c6cba'
EXPECTED = '27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c'


def busy():
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return (sum(ticks) - ticks[3] - ticks[4]) / os.sysconf('SC_CLK_TCK')


def children():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def run(compiler, work, report, optimization):
    os.environ.update(TMPDIR=str(work), GOOSEW_DAEMON='0')
    source = work / 'frozen'
    source.mkdir()
    with sp.Popen(['git', 'archive', SOURCE, 'selfhost/*.goose', 'native', 'stdlib',
                   'examples/squares.goose'], cwd=ROOT, stdout=sp.PIPE) as archive:
        sp.run(['tar', 'xf', '-', '-C', source], stdin=archive.stdout, check=True)
    if archive.returncode:
        raise RuntimeError('git archive failed')
    os.chdir(source)
    tools = {k: digest(Path(shutil.which(k))) for k in ('clang', 'ld.lld')}
    tools['after'] = digest(compiler)
    data = dict(source=SOURCE, optimization=optimization, tools=tools, cpus=sorted(os.sched_getaffinity(0)), trials=[])
    flags = ['--stdlib', 'stdlib', '-O2']
    cflags = ['--stdlib', 'stdlib', optimization, '--target', 'c', '--run', '--cc', 'clang']
    sp.run([compiler, 'examples/squares.goose', *cflags, '-o', work / 'prime'],
           stdout=sp.DEVNULL, check=True)
    cache = work / 'goosew-c-obj'
    primed = objects(cache)
    rt = primed.pop('runtime.c')
    stamp = rt.stat().st_mtime_ns
    for path in primed.values():
        path.unlink()

    out = work / 'compiler'
    binary = work / 'compiler.bin'
    main = 'selfhost/main.goose'
    for mode in ('runtime', 'repeat'):
        binary.unlink(missing_ok=True)
        load = os.getloadavg()
        start, cpu = busy(), children()
        elapsed, status, stdout, stderr = native([compiler, main, *cflags, '-o', out], out)
        seconds = elapsed / 1e6
        used = children() - cpu
        background = (busy() - start - used) / seconds
        # The linked compiler prints usage and returns 2 when run without arguments.
        if status != 2 or b'Usage: goosew' not in stdout:
            raise RuntimeError(f'{status} {stdout[:200]} {stderr[-2000:]}')
        stamps = {p.name: p.stat().st_mtime_ns for p in cache.glob('*.o')}
        if mode == 'runtime':
            data['units'] = sorted(objects(cache))
            previous = stamps
        if stamps != previous or stamps[rt.name] != stamp:
            raise ValueError('Unexpected change in cached objects')
        check = work / 'check.wasm'
        check.unlink(missing_ok=True)
        sp.run([binary, main, *flags, '--wasm-memory64', '--wasm-max-pages', '4194304',
                '--jobs', '1', '-o', check], check=True)
        trial = dict(mode=mode, wall=seconds, cpu=used, other_cpus=background, load_start=load,
                     bytes=binary.stat().st_size, sha256=digest(binary), wasm=digest(check))
        print(trial, flush=True)
        if trial['wasm'] != EXPECTED:
            raise ValueError('Rebuilt Wasm64 differs from the frozen reference')
        data['trials'].append(trial)
        report.write_text(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('-O', choices=['0', '2'], default='2', help='Goose and Clang build optimization level', dest='opt')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
        run(args.compiler.resolve(), Path(temp), args.report.resolve(), '-O' + args.opt)
