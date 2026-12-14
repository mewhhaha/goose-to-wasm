"""Check successful output, diagnostics and the publication barrier."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(repo / 'selfhost/wasm-jobs'))
cases = runpy.run_path(str(repo / 'selfhost/wasm-jobs/check.py'))['CASES']
root = Path(sys.argv[1]).resolve()
sha = lambda b: hashlib.sha256(b).hexdigest()
cases['collision'] = ('fn main() { print(7); }\n', 'output would overwrite')
cases['packed'] = (''.join(f'fn add_{i}(x: i64) -> i64 {{ return x + {i}; }}\n' for i in range(100)) +
                   'fn main() { var x: i64 = 0; ' + ''.join(f'x = add_{i}(x); ' for i in range(100)) +
                   'print(x); }\n', '')
results = {}
with tempfile.TemporaryDirectory(dir=root) as work:
    cwd = Path(work)
    (cwd / 'message.txt').write_text('worker input\n')
    for name, (source, error) in cases.items():
        src = name + '.goose'
        (cwd / src).write_text(source)
        out = cwd / (src if name == 'collision' else 'out')
        if name != 'collision':
            out.write_bytes(b'keep me')
        initial = out.read_bytes()
        for mode in ('stock', 'overlap', 'stream', 'both'):
            binary = root / ('stock' if mode == 'stock' else 'overlap')
            lib = root / ('stock.so' if mode == 'stock' else 'ffi/target/release/libgoose_wtime_aot.so')
            env = dict(os.environ, GOOSE_PROBE=mode, PROBE_CHECK_JOBS='1', GOOSEW_DAEMON='0', GOOSEW_WTIME_AOT_LIB=str(lib))
            for key in ('PROBE_TRACE', 'WTIME_AOT_BIN', 'WTIME_AOT_TIMINGS'):
                env.pop(key, None)
            out.write_bytes(initial)
            proc = subprocess.run([binary, src, '--stdlib', repo/'stdlib', '--target', 'aot-x64',
                                   '--jobs', '8', '-O2', '-o', out.name], cwd=cwd, env=env,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if name == 'workers':
                # The standalone ELF target has no queue host. Admission errors must survive replay.
                if proc.returncode != 2 or b'hardware_threads' not in proc.stderr or out.read_bytes() != initial:
                    raise RuntimeError(name, mode, proc.returncode, proc.stderr)
            elif error:
                if proc.returncode != 1 or error.encode() not in proc.stderr or out.read_bytes() != initial:
                    raise RuntimeError(name, mode, proc.returncode, proc.stderr)
            elif proc.returncode != 0 or out.read_bytes() == initial:
                raise RuntimeError(name, mode, proc.returncode, proc.stderr)
            observed = dict(exit=proc.returncode, stderr=sha(proc.stderr), stdout=sha(proc.stdout),
                            output=sha(out.read_bytes()))
            if name == 'packed' and subprocess.check_output([out], cwd=cwd, timeout=10).strip() != b'4950':
                raise RuntimeError('wrong packed output')
            if results.setdefault(name, observed) != observed:
                raise RuntimeError(name, mode, observed, results[name])
        print(name, 'ok', flush=True)
(root/'checks.json').write_text(json.dumps(results, indent=2)+'\n')
