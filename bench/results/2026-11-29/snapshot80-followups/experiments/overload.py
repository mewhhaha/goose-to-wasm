"""Compare an unchanged caller after its imported overload set changes."""
import argparse
import hashlib
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('compiler', type=Path)
parser.add_argument('--stdlib', required=True, type=Path)
parser.add_argument('--runner', required=True, type=Path)
parser.add_argument('--output', required=True, type=Path)
args = parser.parse_args()

with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    imported = d/'helper.goose'
    caller = d/'main.goose'
    caller.write_text('import helper; fn main() { let n: i64 = 7; print(helper::pick(n)); }')
    functions = ['fn pick<T>(x: T) -> i64 { return 10; }', 'fn pick(x: i64) -> i64 { return 20; }']
    def publish(source):
        pending = imported.with_suffix('.tmp')
        pending.write_text('namespace helper;\n' + source)
        pending.replace(imported)
    publish(functions[0])
    cmd = [args.compiler.resolve(), caller, '--stdlib', args.stdlib.resolve(), '--jobs', '8', '-O0']
    p = subprocess.Popen([*cmd, '--watch', '--cache-dir', d/'cache', '-o', d/'watch.wasm'],
                         cwd=d, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    messages = queue.Queue()
    def output():
        for line in p.stderr:
            messages.put(line)
        messages.put(None)
    threading.Thread(target=output, daemon=True).start()
    rows = []
    try:
        for label, change, expected in [
            ('generic', None, '10'), ('add concrete overload', '\n'.join(functions), '20'),
            ('duplicate concrete overload', '\n'.join([*functions, functions[1]]), None),
            ('restore generic', functions[0], '10')]:
            if change is not None:
                publish(change)
            diagnostics = bytearray()
            while True:
                line = messages.get(timeout=30)
                if line is None:
                    raise RuntimeError(diagnostics.decode())
                if line == b'goosew: watching for changes\n':
                    break
                diagnostics.extend(line)
            fresh = subprocess.run([*cmd, '-o', d/'fresh.wasm'], cwd=d, capture_output=True)
            assert (fresh.returncode == 0) == (expected is not None), (label, fresh.stderr)
            assert fresh.stderr == diagnostics
            row = dict(edit=label, exit=fresh.returncode)
            if expected is not None:
                assert (d/'watch.wasm').read_bytes() == (d/'fresh.wasm').read_bytes()
                actual = subprocess.check_output(['node', args.runner.resolve(), d/'watch.wasm'], text=True).strip()
                assert actual == expected, (label, actual, expected)
                row.update(result=actual, wasm=hashlib.sha256((d/'watch.wasm').read_bytes()).hexdigest())
            else:
                row['diagnostic'] = fresh.stderr.decode().replace(str(d), '<work>')
            rows.append(row)
    finally:
        p.terminate()
        p.wait(timeout=10)
    args.output.write_text(json.dumps(rows, indent=2)+'\n')
