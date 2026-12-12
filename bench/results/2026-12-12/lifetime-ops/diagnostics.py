"""Reproduce the probes with a baseline compiler, production runner and counter runner."""
from compare import BASE, HERE, FLAGS, PIN, SHA, digest, unpack
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile

os.environ['GOOSEW_DAEMON'] = '0'
d, native, runner, counter = (Path(arg).resolve() for arg in sys.argv[1:])
unpack(d / 'source', BASE)
unpack(d / 'frozen', PIN)
ref = d / 'reference.wasm'
subprocess.run([native, *FLAGS, '-o', ref], cwd=d / 'frozen', check=True)
if digest(ref) != SHA:
    raise RuntimeError('Unexpected frozen output')


def probe(case, tool=None):
    with tempfile.TemporaryDirectory(dir=d) as td:
        tree = Path(td) / 'compiler'
        shutil.copytree(d / 'source', tree)
        if case != 'base':
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-i', HERE / f'{case}.patch'],
                           cwd=tree, check=True)
        if tool:
            helper = HERE.parent / 'stage-speed' if tool == 'fingerprints' else HERE
            subprocess.run([sys.executable, helper / f'{tool}.py', tree], check=True)
        guest = tree / 'compiler.wasm'
        subprocess.run([native, *FLAGS, '-o', guest], cwd=tree, check=True)
        host = runner if tool == 'visits' else counter
        output, stats = tree / 'out.wasm', tree / 'stats.json'
        result = subprocess.run([host, '--memory-limit-mib', '262144', guest, '--',
                                 *FLAGS, '--jobs', '1', '--wasm-stats', stats, '-o', output],
                                capture_output=True, cwd=d / 'frozen', check=True)
        if ref.read_bytes() != output.read_bytes():
            raise RuntimeError('Output mismatch')
        if tool == 'fingerprints':
            return result.stderr
        if tool == 'visits':
            return result.stdout
        data = json.loads(stats.read_text())
        record = {'guest_sha256': digest(guest), 'lifetime': data['lifetime_ns']}
        if tool:
            record['lines'] = result.stdout.decode().splitlines()
        return record


counts = {name: probe(name) for name in ['base', 'v1', 'v2', 'slim']}
for name in ['base', 'slim']:
    for tool in ['phases', 'passes']:
        counts[name][tool] = probe(name, tool)
    (d / ('slim-visits.txt' if name == 'slim' else 'visits.txt')).write_bytes(probe(name, 'visits'))
before = probe('base', 'fingerprints')
if not before or before != probe('slim', 'fingerprints'):
    raise RuntimeError('Checker state mismatch')
(d / 'fingerprints.txt').write_bytes(before)
(d / 'instructions.json').write_text(json.dumps(counts, indent=2) + '\n')
