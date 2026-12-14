"""Repeat the short builds at background CPU use comparable to the upstream run."""
import json
from pathlib import Path
import subprocess
import sys
import time

from measure import busy

root = Path.cwd().parent
reference = json.loads((root / 'upstream-1.json').read_text())
target = reference['other_cpus']
margin = 1.5
deadline = time.monotonic() + 300
report = dict(background_target=target, margin=margin, trials=[], excluded=[])
attempt = 5
for i in range(5):
    for mode in (('direct', 'aot') if i % 2 == 0 else ('aot', 'direct')):
        while True:
            if time.monotonic() > deadline:
                raise SystemExit('Not enough matching intervals')
            # Avoid starting runs when the machine is far outside the desired range.
            start = time.monotonic()
            before = busy()
            time.sleep(1)
            pre = (busy() - before) / (time.monotonic() - start)
            if abs(pre - target) > 3:
                continue
            attempt += 1
            subprocess.run([sys.executable, '-B', Path(__file__).with_name('measure.py'),
                            mode, str(attempt)], check=True)
            row = json.loads((root / f'{mode}-{attempt}.json').read_text())
            if row['sha256'] != json.loads((root / f'{mode}-1.json').read_text())['sha256']:
                raise ValueError(f'Output changed for {mode}')
            row['pre_cpus'] = pre
            accepted = abs(row['other_cpus'] - target) <= margin
            report['trials' if accepted else 'excluded'].append(row)
            (root / 'matched.json').write_text(json.dumps(report, indent=2) + '\n')
            if accepted:
                break
