"""Time matched Blot2 compiler and AOT-host pairs in a private source tree."""
import argparse
import hashlib
import json
import os
import resource
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'blot2-rebuilds'))
from measure import digest, tree_digest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--compiler', type=Path, action='append', required=True)
parser.add_argument('--host', type=Path, action='append')
parser.add_argument('--blot', required=True, type=Path)
parser.add_argument('--stdlib', required=True, type=Path)
parser.add_argument('--rounds', default=5, type=int)
parser.add_argument('--mode', choices=('cold', 'cold-O2', 'unchanged', 'scalar', 'structural'), required=True)
parser.add_argument('--output', required=True, type=Path)
args = parser.parse_args()
bins = [p.resolve() for p in args.compiler]
hosts = [p.resolve() for p in args.host or []]
if hosts and len(hosts) != len(bins):
    parser.error('Supply one --host for each compiler or omit all hosts')


def run(cmd):
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.monotonic()
    result = subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL)
    wall = (time.monotonic() - start) * 1000
    end = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (end.ru_utime - usage.ru_utime + end.ru_stime - usage.ru_stime) * 1000
    return wall, cpu, result.stderr


report = dict(blot=tree_digest(args.blot), stdlib=tree_digest(args.stdlib),
              compilers=[digest(p) for p in bins], hosts=[digest(p) for p in hosts],
              jobs=8, mode=args.mode, load_start=os.getloadavg(), rows=[])
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work / 'blot'
    shutil.copytree(args.blot, src)
    entry = src / 'compiler-goose/src/main.goose'
    edit = entry.with_name('compile.goose')
    original = edit.read_text()
    brace = original.index('{', original.index('fn compile(')) + 1
    product = None
    for rev in range(args.rounds + 1):
        body = ''
        if rev and args.mode == 'scalar':
            body = f' var probe: i64 = {rev}; probe += 1; '
        if rev and args.mode == 'structural':
            items = ', '.join(str(k) for k in range(rev + 2))
            body = f' var p: u8[>..] = [{items}]; var v: u8[>..]& = p; if v.len > 1000 {{ v.push(1); }} '
        edit.write_text(original[:brace] + body + original[brace:])
        diagnostics = set()
        for step in range(len(bins)):
            i = (step + rev) % len(bins)
            wasm, stats = work / 'out.wasm', work / 'stats'
            cache = [] if args.mode.startswith('cold') else ['--cache-dir', work / f'cache{i}']
            ms, cpu, stderr = run([bins[i], entry, '--stdlib', args.stdlib.resolve(), '--target', 'wasm-direct',
                              '--library', '--reachable-program', '--expansion-node-limit', '1000000',
                              '--wasm-memory64', '--wasm-max-pages', '65536', '--jobs', '8', '-O2' if args.mode == 'cold-O2' else '-O0',
                              *cache, '--wasm-stats', stats, '-o', wasm])
            diagnostics.add(stderr)
            st = json.loads(stats.read_bytes())
            if args.mode == 'unchanged' and rev:
                assert st.get('cache_hit'), st
            row = dict(rev=rev, variant=i, compile_ms=ms, compiler_cpu_ms=cpu, wasm=digest(wasm),
                       diagnostics=hashlib.sha256(stderr).hexdigest(),
                       lifetime_ms=st.get('lifetime_ns', 0)/1e6, checker_ms=(st.get('typecheck_ns', 0)-st.get('lifetime_ns', 0))/1e6)
            if hosts:
                timing, fib = work/'timing', work/'fib.wasm'
                fib.unlink(missing_ok=True)
                wall, _, _ = run([hosts[i], '--inc-cache', work / f'host{i}', '--timing-json', timing, wasm,
                               '--entry', 'blot_goose_main', '--', 'build-project', src/'benchmarks/idiomatic/fibonacci.blot',
                               fib, '--std-root', src/'std', '--prelude', src/'std/prelude.blot'])
                timings = json.loads(timing.read_bytes())
                row.update(aot_ms=timings['compile_ns']/1e6, guest_ms=timings['run_ns']/1e6,
                           host_ms=wall, e2e_ms=ms+wall, product=digest(fib))
                if product is None:
                    product = row['product']
                assert product == row['product']
            report['rows'].append(row)
        assert len(diagnostics) == 1
        if not hosts:
            assert len({r['wasm'] for r in report['rows'] if r['rev'] == rev}) == 1
report['load_end'] = os.getloadavg()
args.output.write_text(json.dumps(report, indent=2) + '\n')
