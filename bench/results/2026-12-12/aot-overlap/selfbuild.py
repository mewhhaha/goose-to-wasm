"""Build the frozen compiler with overlap and run it against a native reference."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from bench import FLAGS, LIB, ELF, digest

root = Path(sys.argv[1]).resolve()
env = dict(os.environ, GOOSEW_DAEMON='0', GOOSEW_WTIME_AOT_LIB=str(root/'ffi/target/release'/LIB),
           GOOSE_PROBE='overlap', PROBE_CHECK_JOBS='1', PROBE_TRACE='1')
env.pop('WTIME_AOT_BIN', None)
with tempfile.TemporaryDirectory(dir=root) as work:
    cwd = Path(work)
    for folder in ('selfhost', 'stdlib', 'native'):
        shutil.copytree(root/'frozen'/folder, cwd/folder)
    elf = cwd/'compiler'
    proc = subprocess.run([root/'overlap', *FLAGS, '--jobs', '8', '--target', 'aot-x64', '-o', elf],
                          cwd=cwd, env=env, check=True, capture_output=True, timeout=120)
    if b'probe used' not in proc.stderr or digest(elf) != ELF:
        raise RuntimeError('Expected overlap and the reference executable', proc.stderr)
    for cmd, output in [([root/'stock'], 'reference.wasm'),
                        ([elf, '--allow-files', cwd, '--'], 'guest.wasm')]:
        subprocess.run([*cmd, *FLAGS, '--jobs', '1', '-o', output], cwd=cwd, env=env,
                       stdin=subprocess.DEVNULL, check=True, timeout=120)
    guest = cwd/'guest.wasm'
    if guest.read_bytes() != (cwd/'reference.wasm').read_bytes():
        raise RuntimeError('Different compiler output')
    result = dict(elf=digest(elf), guest=digest(guest), bytes=guest.stat().st_size,
                  trace=proc.stderr.decode().splitlines())
    print(result)
    (root/'selfbuild.json').write_text(json.dumps(result, indent=2)+'\n')
