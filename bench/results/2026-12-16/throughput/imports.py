"""Measure eight parser workers on matched 32-file inputs with different skew."""
import json
import os
from pathlib import Path
import sys
import tempfile

from compare import ROOT, build, digest

drivers = {k: Path(v).resolve() for k, v in zip(['static', 'queue'], sys.argv[1:], strict=True)}
report = dict(tools={k: digest(v) for k, v in drivers.items()}, trials=[])
os.environ['GOOSEW_DAEMON'] = '0'
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    src = root / 'main.goose'
    src.write_text(''.join(f'import m{i};\n' for i in range(32)) + 'fn main() { print(f0_0(4)); }\n')
    for heavy in [[0, 8, 16, 24], [0, 9, 18, 27]]:
        for i in range(32):
            functions = 4000 if i in heavy else 10
            (root / f'm{i}.goose').write_text(''.join(
                f'fn f{i}_{j}(x:i64) -> i64 {{ var a = x; for k in 0..10 {{ a += k * 7; }} return a; }}\n'
                for j in range(functions)))
        for i in range(32):
            for key in list(drivers)[::(-1)**i]:
                row = build([drivers[key], src, '--stdlib', ROOT / 'stdlib', '--jobs', '8', '--dump'])
                report['trials'].append(dict(heavy=heavy, driver=key, round=i, **row))
print(json.dumps(report, indent=2))
