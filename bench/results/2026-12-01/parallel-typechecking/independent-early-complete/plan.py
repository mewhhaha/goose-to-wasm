"""Build the guarded launch plan from both independent workers' page traces."""
import argparse
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('output', type=Path)
p.add_argument('planner', type=Path)
p.add_argument('--streamed-trace', type=Path)
p.add_argument('--write-threshold', type=int, default=1)
args = p.parse_args()

with tempfile.TemporaryDirectory(prefix='goose-dual-pages-') as name:
    union = Path(name) / 'union.log.gz'
    stages = set()
    with gzip.open(args.trace, 'rt') as source, gzip.open(union, 'wt') as out:
        for line in source:
            tag, _, fields = line.partition(' ')
            if tag in ('LIVE_DUAL_ACCESS', 'LIVE_DUAL_ACCESS_TABLE'):
                stage, rows = fields.split(' ', 1)
                stages.add(int(stage))
                out.write(f'{tag} 0 {rows}')
            elif tag == 'LIVE_ORDERED_WRITE':
                out.write(line)
    if stages != {0, 1}:
        raise ValueError(f'Both worker stages must be present, saw {sorted(stages)}')
    command = [sys.executable, args.planner, union, args.output, '--tracking-granule', '4',
               '--min-writes-per-window', str(args.write_threshold)]
    if args.streamed_trace:
        command.extend(('--additional-trace', args.streamed_trace))
    subprocess.run(command, check=True)
