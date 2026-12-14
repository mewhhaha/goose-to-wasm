"""Compare complete diagnostics on both sides of the compact filter limits."""
from pathlib import Path
import itertools
import json
import os
import subprocess
import sys
import tempfile

base, reuse = [Path(p).resolve() for p in sys.argv[1:]]
os.environ['GOOSEW_DAEMON'] = '0'
with tempfile.TemporaryDirectory() as directory:
    source = Path(directory) / 'branch.goose'
    summary = {}
    for count, locals_, read, owner in itertools.product((1, 63, 64, 65, 72), (0, 1, 2), ('0', 'global', 'local'), ('a', 'b')):
        if not locals_ and read == 'local':
            continue
        globals_text = ''.join(f'var g{i}: i64& = a[0];\n' for i in range(count))
        locals_text = ''.join(f'    let r{i}: i64& = x[0];\n' for i in range(locals_))
        expr = {'0': '0', 'local': f'r{locals_ - 1}', 'global': f'g{count - 1}'}[read]
        source.write_text(f"""var a: i64[>..] = [1];
var b: i64[>..] = [2];
{globals_text}fn choose(left: bool, x: i64[>..]&) {{
{locals_text}    if left {{ x.clear(); print(0); }}
    else {{ x.clear(); print({expr}); }}
}}
fn main() {{ choose(true, {owner}); choose(false, {owner}); }}
""")
        results = []
        for compiler in (base, reuse):
            r = subprocess.run([compiler, source, '--check'], capture_output=True)
            results.append((r.returncode, r.stdout, r.stderr))
        assert results[0] == results[1], (source.read_text(), results)
        code, stdout, stderr = results[0]
        assert code in (0, 1) and not stdout, results
        if code:
            assert b'shrink invalidates' in stderr or b'may hold a reference' in stderr, stderr[:500]
        key = 'rejected' if code else 'accepted'
        summary[key] = summary.get(key, 0) + 1
    print(json.dumps(summary, indent=2))
