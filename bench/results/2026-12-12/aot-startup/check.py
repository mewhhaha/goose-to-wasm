"""Run worker diagnostics without any engine or compiler cache."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root / 'selfhost/wasm-jobs'))
tools = runpy.run_path(str(root/'selfhost/wasm-jobs/check.py'))
compile_case = tools['compile_case']
wide = tools['WIDE']
native, runner, guest, output = (Path(s).resolve() for s in sys.argv[1:])
os.environ['GOOSEW_DAEMON'] = '0'
with tempfile.TemporaryDirectory() as tmp:
    cwd = Path(tmp)
    tools['stage_sources'](cwd)
    (cwd/'message.txt').write_text('worker input\n')
    host = [runner, '--memory-limit-mib', '262144', '--threads', '8', guest, '--']
    results = {}
    for name, (source, error) in tools['CASES'].items():
        file = name+'.goose'
        (cwd/file).write_text(source)
        flags = ['-O0'] if name == 'sorting' else ['-O2']
        if name not in ('proof', 'sorting'):
            flags.extend(wide)
        ref = compile_case(cwd, [native], file, flags, error, '1', None)
        used = None if name == 'coro' else name != 'proof'
        actual = compile_case(cwd, host, file, flags, error, '2', used)
        if ref != actual:
            raise ValueError(name, ref, actual)
        results[name] = actual
    output.write_text(json.dumps(results, indent=2) + '\n')
