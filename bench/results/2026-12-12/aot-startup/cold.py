"""Measure complete cold builds and time translation separately on the same invocation."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'stage-speed'))
from measure import trial, digest, SHA, PIN

os.environ['GOOSEW_DAEMON'] = '0'
d = Path(sys.argv[1]).resolve()
out = d / (sys.argv[2] + '.json')
rounds = int(sys.argv[3])
hosts = sys.argv[4].split(',')
guests = sys.argv[5:]
assert digest(d/'ref.wasm') == SHA
ref = (d/'ref.wasm').read_bytes()
runs = []
result = dict(source=PIN, compiler='5e9fbc75eb873067b6c9c4d201793909dfd57691',
              sha256={k:digest(d/k) for k in [*(guest+'.wasm' for guest in guests),
                                              'ref.wasm', *(name.split('-')[0] for name in hosts)]},
              runs=runs)
for r in range(rounds):
    for guest in guests[::1 if r%2==0 else -1]:
        for name in hosts[::1 if r%2==0 else -1]:
            exe, _, mode = name.partition('-')
            for var in ['EXPERIMENT_DOUBLE','EXPERIMENT_MODE']:
                os.environ.pop(var, None)
            if mode == 'double':
                os.environ['EXPERIMENT_DOUBLE'] = '1'
            elif mode and mode != 'fast':
                os.environ['EXPERIMENT_MODE'] = mode
            timing = d/'timing.json'
            timing.unlink(missing_ok=True)
            cmd = [d/exe, '--memory-limit-mib', '262144', '--threads', '8', '--timing-json', timing]
            if mode=='fast':
                cmd.append('--fast')
            cmd.extend([d/(guest+'.wasm'), '--'])
            worker = guest=='worker'
            row = trial(cmd, 2 if worker else 1, worker, d, d/'frozen', ref)
            row.update(json.loads(timing.read_text()), host=name, guest=guest, round=r+1)
            runs.append(row)
            print(r+1, guest, name, *(round(row[k]/1e9,3) for k in ('compile_ns','run_ns')),
                  round(row['wall'],3), round(row['cpu'],3), round(row['instructions']/1e9,3),flush=True)
            out.write_text(json.dumps(result, indent=2)+'\n')
