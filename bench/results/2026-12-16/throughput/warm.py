"""Recheck the all-hit path in alternating pairs with one shared object cache."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from compare import BASE, ROOT, FLAGS, build, digest

drivers = {k: Path(v).resolve() for k, v in zip(['before', 'after'], sys.argv[1:], strict=True)}
report = dict(base=BASE, tools={k: digest(v) for k, v in drivers.items()}, trials=[])
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(GOOSEW_DAEMON='0', TMPDIR=tmp)
    with sp.Popen(['git', 'archive', BASE, 'selfhost/*.goose', 'native', 'stdlib'],
                  cwd=ROOT, stdout=sp.PIPE) as archive:
        sp.run(['tar', 'xf', '-', '-C', tmp], stdin=archive.stdout, check=True)
    assert not archive.returncode
    os.chdir(tmp)
    flags = [*FLAGS, '--target', 'c', '--cc', 'clang-23', '--run', '-O2', '-o', 'compiler']
    binary = Path('compiler.bin')
    build([drivers['before'], *flags], usage=True)
    report['binary'] = digest(binary)
    cache = Path('goosew-c-obj')
    stamps = {f: f.stat().st_mtime_ns for f in cache.glob('*.o')}
    assert stamps
    for i in range(12):
        for key in list(drivers)[::(-1)**i]:
            binary.unlink()
            row = build([drivers[key], *flags], usage=True)
            assert digest(binary) == report['binary']
            assert {f: f.stat().st_mtime_ns for f in cache.glob('*.o')} == stamps
            report['trials'].append(dict(mode='warm', driver=key, round=i, **row))
    os.chdir(ROOT)
print(json.dumps(report, indent=2))
