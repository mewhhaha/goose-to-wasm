#!/usr/bin/env python3
"""Run the serial timeline against the exact workload from an existing report."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('compiler', type=Path)
p.add_argument('reference', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--jobs', type=int, default=8)
args = p.parse_args()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
reference = json.loads(args.reference.read_text())
env = {key: value for key, value in os.environ.items() if not key.startswith('GOOSE_')}
trace = out / 'timeline.tsv'
trace.unlink(missing_ok=True)
env['GOOSE_BODY_TIMELINE'] = str(trace)
wasm = out / 'timeline.wasm'
stats = out / 'timeline-phases.json'
command = [str(args.compiler.resolve()), *reference['options'][1:],
           '--jobs', str(args.jobs), '--wasm-stats', str(stats), '-o', str(wasm)]
result = subprocess.run(command, env=env, capture_output=True, check=True)
wasm_hash = hashlib.sha256(wasm.read_bytes()).hexdigest()
diagnostic_hash = hashlib.sha256(result.stderr).hexdigest()
assert wasm_hash == reference['expected']['wasm']
assert diagnostic_hash == reference['expected']['warnings']
assert trace.stat().st_size
(out / 'timeline-proof.json').write_text(json.dumps({
    'compiler': hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
    'wasm': wasm_hash, 'warnings': diagnostic_hash, 'command': command,
}, indent=2) + '\n')
