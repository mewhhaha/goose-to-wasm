#!/usr/bin/env python3
"""Check that an early result cannot bypass the ordered expansion budget."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('compiler', type=Path)
p.add_argument('reference', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
reference = json.loads(args.reference.read_text())
base = [str(args.compiler.resolve()), *reference['options'][1:]]
option = base.index('--expansion-node-limit')
base[option + 1] = '5757'
env = {key: value for key, value in os.environ.items() if not key.startswith('GOOSE_')}
worker = dict(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD='9603:9854:660668',
              GOOSE_NATIVE_OWNERSHIP='1', GOOSE_NATIVE_PUBLICATION='1',
              GOOSE_NATIVE_GRANULE='4', GOOSE_NATIVE_NODE_MERGE='1',
              GOOSE_NATIVE_STATE_FAST='1', GOOSE_NATIVE_TRACE_DIRECT='1',
              GOOSE_NATIVE_LOOK_BRIEF='1', GOOSE_NATIVE_STATE='install',
              GOOSE_COMPILE_PREDECESSOR='1', GOOSE_NATIVE_EXPANSION_LEDGER='1')
with tempfile.TemporaryDirectory(prefix='goose-compile-budget-') as tmp:
    command = [*base, '--jobs', '8', '-o', str(Path(tmp) / 'output')]
    baseline = subprocess.run(command, env=env, capture_output=True, timeout=90)
    candidate = subprocess.run(command, env=env | worker, capture_output=True, timeout=90)
assert candidate.returncode == baseline.returncode != 0
assert b'LIVE_EXPANSION_LIMIT 5079 679 5757\n' in candidate.stderr
assert b'LIVE_STATE_INSTALLED\n' not in candidate.stderr
expected = b''.join(line for line in baseline.stderr.splitlines(keepends=True)
                    if b': error: ' in line or b': warning: ' in line)
actual = b''.join(line for line in candidate.stderr.splitlines(keepends=True)
                  if b': error: ' in line or b': warning: ' in line)
assert expected and actual == expected
proof = dict(compiler=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
             returncode=baseline.returncode, limit=5757,
             diagnostics=expected.decode(), worker_log=candidate.stderr.decode())
args.output.write_text(json.dumps(proof, indent=2) + '\n')
