#!/usr/bin/env python3
"""Keep all run summaries and one full trace pair per launch."""
import argparse
import gzip
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=Path)
p.add_argument('directory', type=Path)
args = p.parse_args()
args.directory.mkdir(parents=True, exist_ok=True)
data = json.loads(args.run.read_text())
for row in data['rows']:
    for side in ('predecessor', 'ordered'):
        if side in row:
            del row[side]['candidates']

with gzip.GzipFile(args.directory / 'measurements.json.gz', 'wb', mtime=0) as output:
    output.write((json.dumps(data, indent=2) + '\n').encode())

with gzip.open(args.run.with_suffix('.log.gz'), 'rb') as log, \
     gzip.GzipFile(args.directory / 'selected-frames.log.gz', 'wb', mtime=0) as output:
    keep = False
    for line in log:
        if line.startswith(b'RUN '):
            keep = line.endswith(b'wasm 0\n')
        if keep:
            output.write(line)
