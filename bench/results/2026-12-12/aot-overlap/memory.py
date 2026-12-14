"""Sample aggregate Linux proportional memory of each compiler process tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from bench import FLAGS, LIB, ELF, digest


def sample(pid):
    proc = Path('/proc')/str(pid)
    try:
        children = (proc/'task'/str(pid)/'children').read_text().split()
        lines = (proc/'smaps_rollup').read_text().splitlines()
    except (ProcessLookupError, FileNotFoundError):
        return 0
    own = sum(int(s.split()[1]) for s in lines if s.startswith('Pss:'))
    return own + sum(sample(child) for child in children)


root = Path(sys.argv[1]).resolve()
data = []
for i in range(3):
    for mode in (('stock', 'overlap') if i % 2 == 0 else ('overlap', 'stock')):
        out = root/'memory.elf'
        out.unlink(missing_ok=True)
        lib = root / ('stock.so' if mode=='stock' else 'ffi/target/release/'+LIB)
        env = dict(os.environ, GOOSEW_DAEMON='0', GOOSEW_WTIME_AOT_LIB=str(lib),
                   GOOSE_PROBE=mode, PROBE_TRACE='1', PROBE_CHECK_JOBS='1')
        env.pop('WTIME_AOT_BIN', None)
        with subprocess.Popen([root/mode, *FLAGS, '--jobs', '8', '--target', 'aot-x64', '-o', out],
                              cwd=root/'frozen', env=env, stdin=subprocess.DEVNULL,
                              stderr=subprocess.PIPE) as p:
            peak = 0
            while p.poll() is None:
                peak = max(peak, sample(p.pid))
                time.sleep(0.02)
            log = p.stderr.read()
        if p.returncode or digest(out) != ELF or (mode=='overlap' and b'probe used' not in log):
            raise RuntimeError(mode, p.returncode, log)
        data.append(dict(mode=mode, round=i+1, peak_pss_kib=peak))
        print(data[-1], flush=True)
(root/'memory.json').write_text(json.dumps(data, indent=2)+'\n')
