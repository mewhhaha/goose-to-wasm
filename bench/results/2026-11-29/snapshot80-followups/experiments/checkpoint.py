"""Compare a typed-prefix checkpoint with ordinary watch on same-width scalar revisions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--compiler', type=Path, required=True, help='compiler with checkpoint.patch and bridge.c')
parser.add_argument('--watch-compiler', type=Path, required=True)
parser.add_argument('--blot', type=Path, required=True)
parser.add_argument('--stdlib', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()


def reader(stream, messages):
    for line in stream:
        messages.put(line)
    messages.put(None)


def receive(messages, marker):
    diagnostics = []
    while True:
        line = messages.get(timeout=60)
        if line is None:
            raise RuntimeError(b''.join(diagnostics).decode())
        if line.rstrip() == marker:
            return diagnostics
        diagnostics.append(line)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    src = work / 'blot'
    shutil.copytree(args.blot, src)
    entry = src / 'compiler-goose/src/main.goose'
    edit = entry.with_name('compile.goose')
    original = edit.read_text()
    brace = original.index('{', original.index('fn compile(')) + 1

    def write_edit(number):
        pending = edit.with_suffix('.pending')
        pending.write_text(original[:brace] + f' var probe: i64 = 1234{number}; probe += 1; ' + original[brace:])
        pending.replace(edit)

    flags = [entry, '--stdlib', args.stdlib.resolve(), '--library', '--reachable-program',
             '--expansion-node-limit', '1000000', '--wasm-memory64', '--wasm-max-pages', '65536', '--jobs', '8', '-O0']
    cache = work / 'certificates'
    cache.mkdir()
    compiler = args.compiler.resolve()
    control = args.watch_compiler.resolve()
    write_edit(9)
    subprocess.run([compiler, *flags, '--cache-dir', cache, '-o', work/'prime'], check=True, capture_output=True)
    for f in cache.iterdir():
        if f.suffix not in ('.life', '.isl', '.isld'):
            f.unlink()
    cache.chmod(0o555)
    write_edit(0)
    processes = []
    report = dict(compiler=sha(compiler), control=sha(control), jobs=8, load_start=os.getloadavg(), rows=[])
    try:
        commands = [
            ('watch', control, ['--watch', '--cache-dir', work/'watch-cache']),
            ('checkpoint', compiler, ['--cache-dir', cache]),
        ]
        channels = {}
        for name, exe, mode_flags in commands:
            settings = dict(os.environ)
            if name == 'checkpoint':
                settings['GOOSE_PREFIX_EXPERIMENT'] = '1'
            p = subprocess.Popen([exe, *flags, *mode_flags, '--wasm-stats', work/(name+'.stats'),
                                  '-o', work/name], stdin=subprocess.PIPE, stderr=subprocess.PIPE, env=settings)
            processes.append(p)
            messages = queue.Queue()
            threading.Thread(target=reader, args=(p.stderr, messages), daemon=True).start()
            channels[name] = (p, messages)
            if name == 'watch':
                receive(messages, b'goosew: watching for changes')
                p.send_signal(signal.SIGSTOP)
            else:
                prefix = receive(messages, b'CHECKPOINT')
                note = next(line for line in prefix if line.startswith(b'PREFIX '))
                ns, specs, symbols = map(int, note.split()[1:])
                report.update(prefix_ms=ns/1e6, specializations=specs, symbols=symbols)
                assert len(list(Path(f'/proc/{p.pid}/task').iterdir())) == 1
        for r in range(1, 9):
            write_edit(r)
            # The normal watch already has its inotify event queued at the timing boundary.
            modes = ['watch', 'checkpoint'] if r % 2 else ['checkpoint', 'watch']
            row = dict(revision=r)
            diagnostics = {}
            for name in modes:
                p, messages = channels[name]
                start = time.monotonic()
                if name == 'watch':
                    p.send_signal(signal.SIGCONT)
                    diagnostics[name] = receive(messages, b'goosew: watching for changes')
                    elapsed = time.monotonic() - start
                    p.send_signal(signal.SIGSTOP)
                else:
                    p.stdin.write(str(r).encode())
                    p.stdin.flush()
                    tail = receive(messages, b'COMPLETE')
                    elapsed = time.monotonic() - start
                    diagnostics[name] = [x for x in prefix if not x.startswith(b'PREFIX ')] + tail
                row[name+'_ms'] = elapsed*1000
                assert json.loads((work/(name+'.stats')).read_text())['life_cache_hit']
            expected = subprocess.run([control, *flags, '-o', work/'fresh'], check=True, capture_output=True)
            assert all(b''.join(lines) == expected.stderr for lines in diagnostics.values())
            assert sha(work/'fresh') == sha(work/'watch') == sha(work/'checkpoint')
            row['wasm'] = sha(work/'fresh')
            report['rows'].append(row)
    finally:
        for p in processes:
            p.stdin.close()
            p.terminate()
            p.send_signal(signal.SIGCONT)
            p.wait(timeout=20)
        cache.chmod(0o755)
    report['load_end'] = os.getloadavg()
    args.output.write_text(json.dumps(report, indent=2)+'\n')
