"""Interleave two Snapshot 95 compilers on the frozen Direct Wasm64 self-build."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess as sp
import sys
import tempfile
import time
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'direct-wasm64'))
from baseline import FLAGS, MODULES, SOURCE, ROOT, cpu, digest, measure, prepare

EXPECTED = MODULES['v2026.6-6']
CPUS = sorted(os.sched_getaffinity(0))
LIMIT = min(2.0, len(CPUS) / 8)


def quiet():
    t0 = time.monotonic()
    before = cpu()[1]
    time.sleep(0.35)
    return (cpu()[1] - before) / (time.monotonic() - t0) <= LIMIT


def timed(exe, flags, use_perf):
    if use_perf:
        return measure(exe, EXPECTED, flags)
    # A hosted runner may lack a hardware performance counter.
    out = Path('result.wasm')
    out.unlink(missing_ok=True)
    c0, b0 = cpu()
    start = time.monotonic()
    result = sp.run([exe, *flags, '-o', out], stdin=sp.DEVNULL, capture_output=True)
    wall = time.monotonic() - start
    c1, b1 = cpu()
    if result.returncode:
        raise RuntimeError(f'{exe} exited with {result.returncode}: {result.stderr[:500]!r}')
    if digest(out) != EXPECTED:
        raise ValueError(f'Unexpected module from {exe}')
    return dict(ms=round(wall * 1000, 3), cpu_ms=round((c1 - c0) * 1000, 3),
                other_cpus=round((b1 - b0 - (c1 - c0)) / wall, 2))


def run(args):
    tools = dict(before=args.before.resolve(strict=True), atomic=args.atomic.resolve(strict=True))
    output = args.output.resolve()
    if output.exists():
        raise ValueError('Choose a fresh output file')
    flags = [*FLAGS[:-1], args.jobs]
    if args.instructions_only:
        # Count all runs independently of load. Do not select or summarize wall times.
        data = dict(source=SOURCE, flags=flags, wasm_sha256=EXPECTED, affinity=CPUS,
                    compiler_sha256={k: digest(v) for k, v in tools.items()}, trials=[])
        with tempfile.TemporaryDirectory() as work:
            prepare(work)
            for i in range(args.pairs):
                order = list(tools)[::1 if i % 2 == 0 else -1]
                data['trials'].append({k: measure(tools[k], EXPECTED, flags) for k in order})
            os.chdir(ROOT)
        output.write_text(json.dumps(data, indent=1) + '\n')
        for k in tools:
            print(k, median(t[k]['instructions'] for t in data['trials']), 'instructions')
        return
    cpu_model = next(line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                     if line.startswith('model name'))
    data = dict(source=SOURCE, flags=flags, wasm_sha256=EXPECTED, cpu=cpu_model, affinity=CPUS,
                host=platform.platform(), clang=args.prebuilt or sp.check_output([args.cc, '--version'], text=True).splitlines()[0],
                compiler_sha256={k: digest(v) for k, v in tools.items()},
                profile_sha256=dict(before=digest(args.previous_profile), atomic=digest(ROOT/'bootstrap/profile.profdata')),
                seed_c_sha256=json.loads((ROOT/'bootstrap/seed.json').read_bytes())['c_sha256'],
                other_cpus_limit=LIMIT, pairs=args.pairs, trials=[])
    if len(set(data['compiler_sha256'].values())) != 2 or len(set(data['profile_sha256'].values())) != 2:
        raise ValueError('Expected two distinct compilers and profiles')
    with tempfile.TemporaryDirectory() as work:
        prepare(work)
        for exe in tools.values():
            timed(exe, flags, args.perf)
        deadline = time.monotonic() + args.timeout
        output.write_text(json.dumps(data, indent=1) + '\n')
        accepted = 0
        while accepted < args.pairs:
            if time.monotonic() >= deadline:
                raise SystemExit(f'Only {accepted} pairs reached the load target')
            if not quiet():
                continue
            order = list(tools)[::1 if accepted % 2 == 0 else -1]
            rows = {k: timed(tools[k], flags, args.perf) for k in order}
            ok = all(r['other_cpus'] <= LIMIT for r in rows.values())
            data['trials'].append(dict(accepted=ok, builds=rows))
            output.write_text(json.dumps(data, indent=1) + '\n')
            accepted += int(ok)
            print(accepted, len(data['trials']), rows, flush=True)
        os.chdir(ROOT)
    valid = [t['builds'] for t in data['trials'] if t['accepted']]
    for key in tools:
        print(key, median(t[key]['ms'] for t in valid), 'ms')
    print('Median paired change, %', median(100*(t['atomic']['ms']/t['before']['ms']-1) for t in valid))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('atomic', type=Path)
    parser.add_argument('previous_profile', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--cc', default='clang-23')
    parser.add_argument('--prebuilt', help='build toolchain version when using prebuilt executables')
    parser.add_argument('--instructions-only', action='store_true', help='count instructions without screening for load')
    parser.add_argument('--perf', action='store_true', help='include Linux hardware instruction counts')
    parser.add_argument('--jobs', choices=['auto', '1'], default='auto')
    parser.add_argument('--pairs', type=int, default=30)
    parser.add_argument('--timeout', type=int, default=900)
    args = parser.parse_args()
    if args.pairs <= 0 or args.pairs % 2:
        parser.error('Choose an even, positive number of pairs')
    run(args)
