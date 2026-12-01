"""Check failure equivalence when only the first parallel result is affordable."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('report', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
rows = json.loads(args.report.read_text())['rows']
assert [row['arm'] for row in rows] == ['ordinary', 'install']
assert [row['returncode'] for row in rows] == [1, 1]
assert rows[0]['checkpoints'] == [] and rows[1]['checkpoints'] == [[0, 1028193, 1]]
trace = gzip.decompress(args.report.with_suffix('.log.gz').read_bytes())
ordinary, install = trace.split(b'RUN install 8 wasm 0\n', 1)


def diagnostics(text):
    return b''.join(line for line in text.splitlines(keepends=True)
                    if not line.startswith((b'RUN ', b'LIVE_', b'NATIVE_', b'LOOK_EARLY ')))


observed = diagnostics(install)
assert observed == diagnostics(ordinary)
assert b'exceeds 12617 generated nodes' in observed and b'LIVE_EXPANSION_LIMIT ' in install
args.output.write_text(json.dumps({
    'limit': 12617, 'returncodes': [1, 1], 'installed': rows[1]['checkpoints'],
    'diagnostics_equal': True, 'diagnostics_sha256': hashlib.sha256(observed).hexdigest(),
}, indent=2) + '\n')
