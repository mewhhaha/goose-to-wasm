"""Alternate stock and candidate. Keep every attempt and filter only on other CPU use."""
import json
from pathlib import Path
import sys
import time

from bench import trial, busy

root = Path(sys.argv[1]).resolve()
candidate = sys.argv[2]
count = int(sys.argv[3])
report = dict(max_other=12, max_delta=1, candidate=candidate, pairs=[], excluded=[])
deadline = time.monotonic() + 300
while len(report['pairs']) < count and time.monotonic() < deadline:
    start, before = time.monotonic(), busy()
    time.sleep(1)
    if (busy() - before) / (time.monotonic() - start) > report['max_other'] + 1:
        continue
    modes = ['stock', candidate]
    if len(report['pairs']) % 2:
        modes.reverse()
    pair = [trial(root, mode) for mode in modes]
    a, b = [v['other_cpus'] for v in pair]
    ok = max(a,b) <= report['max_other'] and abs(a-b) <= report['max_delta']
    report['pairs' if ok else 'excluded'].append(pair)
    print(len(report['pairs']), 'ok' if ok else 'load', *[(r['mode'],round(r['wall'],3),round(r['other_cpus'],2)) for r in pair], flush=True)
    (root / f'{candidate}-pairs.json').write_text(json.dumps(report,indent=2)+'\n')
