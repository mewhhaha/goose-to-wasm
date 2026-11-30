#!/usr/bin/env python3
"""Verify and time live native ownership on the frozen Blot2 compilation."""
import argparse
from array import array
import gzip
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

WINDOWS = {'early': '9603:9854:660668', 'late': '9721:9854:660668'}
EXPECTED = {
    'wasm': '07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa',
    'ir': '31529c73966db8db36a1c957900357d39bcf517ca6472c85f29b9b4586376d5e',
    'warnings': '5bc327d52343e1b1eb7772a3888bf7a156da8b4eadc9f4aa687cee0b924140fd',
}
FIELDS = ('pairs', 'worker_events', 'prior_events', 'sites', 'worker_keys_ns', 'prior_keys_ns',
          'match_ns', 'alias_ns', 'worker_ready_minus_demand_ns', 'launch_to_demand_ns')
PACKET = ('bytes', 'pages', 'faults', 'rows', 'launch_ns', 'protection_ns', 'worker_ns',
          'pack_ns', 'packet_ready_minus_demand_ns')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def oracle(path):
    words = array('q')
    words.frombytes(path.read_bytes())
    if sys.byteorder != 'little':
        words.byteswap()
    magic, domains, worker, prior, pairs = words[:5]
    assert magic == 0x474F4F5345435552 and domains == 22
    position = 5 + 3*domains + (worker + prior)*(2 + 2*domains) + pairs*2
    rows = []
    for domain in range(domains):
        first, end, _ = words[5+3*domain:8+3*domain]
        size = end - first
        hash_value, count = 1469598103934665603, 0
        for index, canonical in enumerate(words[position:position+size], first):
            if canonical >= 0:
                for item in (index, canonical):
                    hash_value = ((hash_value ^ item)*1099511628211) & ((1 << 64) - 1)
                count += 1
        position += size
        rows.append([domain, count, f'{hash_value:016x}'])
    assert position == len(words)
    return {'pairs': pairs, 'worker_events': worker, 'prior_events': prior, 'aliases': rows}


def parse(stderr):
    result = {'aliases': []}
    warnings = bytearray()
    for line in stderr.splitlines(keepends=True):
        tag, _, fields = line.partition(b' ')
        if tag == b'NATIVE_OWNERSHIP':
            result.update(zip(FIELDS, map(int, fields.split()), strict=True))
        elif tag == b'NATIVE_ALIAS':
            domain, count, fingerprint = fields.decode().split()
            result['aliases'].append([int(domain), int(count), fingerprint])
        elif tag == b'NATIVE_PACKET':
            result['packet'] = dict(zip(PACKET, map(int, fields.split()), strict=True))
        elif tag in (b'LOOK_EARLY', b'LOOK_SERIAL', b'LOOK_PREDECESSOR'):
            begin, end, *_ = map(int, fields.split())
            phase = tag.decode().removeprefix('LOOK_').lower()
            result[phase + '_ns'] = end - begin
        elif tag.startswith((b'NATIVE_', b'LOOK_', b'PEER_')) or tag in (b'OWN', b'SITE'):
            continue
        else:
            warnings.extend(line)
    return result, sha256(warnings).hexdigest()


def paired_wall(rows):
    grouped = {}
    for row in rows:
        if row['round'] >= 0:
            key = row['window'], row['round']
            grouped.setdefault(key, {})[row['mode']] = row
    differences = {}
    for (window, _), modes in grouped.items():
        reference = modes['ordinary']['wall_ns']
        for mode, row in modes.items():
            if mode == 'ordinary':
                continue
            wall = (row['wall_ns'] - reference) / 1e6
            serial = row['serial_ns'] / 1e6
            pair = differences.setdefault(window, {}).setdefault(mode, {'wall_ms': [], 'without_serial_ms': []})
            pair['wall_ms'].append(wall)
            pair['without_serial_ms'].append(wall - serial)
    return {
        window: {mode: {field: statistics.median(values) for field, values in pair.items()}
                 for mode, pair in modes.items()}
        for window, modes in differences.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('compiler', 'entry', 'stdlib', 'oracle', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--rounds', type=int, default=5)
    parser.add_argument('--packet', action='store_true')
    parser.add_argument('--text', action='store_true')
    args = parser.parse_args()
    oracles = {k: oracle(args.oracle / (k + '.events')) for k in WINDOWS}
    command = [args.compiler.resolve(), args.entry.resolve(), '--stdlib', args.stdlib.resolve(),
               '--target', 'wasm-direct', '--wasm-memory64', '--wasm-max-pages', '65536',
               '--library', '--reachable-program', '--expansion-node-limit', '1000000', '-O0']
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ('GOOSE_DELTA_', 'GOOSE_LEASE_', 'GOOSE_CHECK_', 'GOOSE_OWNER_', 'GOOSE_NATIVE_'))}
    result = dict(compiler=digest(args.compiler), flags=list(map(str, command[1:])),
                  cpu_affinity=sorted(os.sched_getaffinity(0)), load_start=os.getloadavg(),
                  oracles=oracles, expected=EXPECTED, rows=[])
    with tempfile.TemporaryDirectory(prefix='goose-native-ownership-') as name, \
         gzip.open(args.output.with_suffix('.log.gz'), 'wb') as logs:
        output = Path(name) / 'output'

        def run(mode, window, jobs, kind, rep):
            switches = env.copy()
            if mode != 'ordinary':
                switches.update(GOOSE_DELTA_CALLS='0', GOOSE_LEASE_LOOKAHEAD=WINDOWS[window])
            if mode == 'text':
                switches['GOOSE_OWNER_TRACE'] = '1'
            if mode in ('native', 'native-packet'):
                switches['GOOSE_NATIVE_OWNERSHIP'] = '1'
            if mode == 'native-packet':
                switches['GOOSE_NATIVE_GRANULE'] = '4'
                switches['GOOSE_NATIVE_PUBLICATION'] = '1'
            cmd = command + ['--jobs', str(jobs)]
            cmd += ['--dump-ir'] if kind == 'ir' else ['-o', output]
            with (output.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stdout, \
                 tempfile.TemporaryFile() as stderr:
                start = time.perf_counter_ns()
                proc = subprocess.run(["timeout", "75", *cmd], env=switches, stdout=stdout, stderr=stderr)
                wall = time.perf_counter_ns() - start
                stderr.seek(0)
                log = stderr.read()
            assert proc.returncode == 0, log[-4000:]
            native, warnings = parse(log)
            output_sha256 = digest(output)
            assert output_sha256 == EXPECTED[kind], (mode, window, jobs, kind, output_sha256)
            assert warnings == EXPECTED['warnings'], (mode, window, jobs, kind, warnings)
            if mode in ('native', 'native-packet'):
                for key, expected in oracles[window].items():
                    assert native[key] == expected, (window, key, native[key], expected)
            if mode == 'native-packet':
                assert native['packet']['bytes'] > 0
            result['rows'].append(dict(mode=mode, window=window, jobs=jobs, kind=kind,
                                       round=rep, wall_ns=wall, output=output_sha256,
                                       warnings=warnings, **native))
            logs.write(f'RUN {mode} {window} {jobs} {kind} {rep}\n'.encode())
            if native['aliases']:
                logs.write(b''.join(line for line in log.splitlines(keepends=True)
                                    if line.startswith((b'NATIVE_', b'LOOK_')) and not line.startswith(b'LOOK_BODIES')))
            print(mode, window, jobs, kind, rep, round(wall / 1e6, 2),
                  round(native.get('worker_ready_minus_demand_ns', 0)/1e6, 2), flush=True)

        modes = ['ordinary', 'shadow', 'native']
        if args.packet:
            modes.append('native-packet')
        if args.text:
            modes.append('text')
        for rep in range(args.rounds):
            for window in WINDOWS:
                for mode in modes[rep % len(modes):] + modes[:rep % len(modes)]:
                    run(mode, window, 8, 'wasm', rep)
        for window in WINDOWS:
            for jobs in (1, 4, 8):
                if jobs != 8 or not args.rounds:
                    for mode in ('ordinary', 'native-packet' if args.packet else 'native'):
                        run(mode, window, jobs, 'wasm', -1)
                # The sparse packet policy targets normal emission, whose state differs from the debug dump.
                for mode in ('ordinary', 'native'):
                    run(mode, window, jobs, 'ir', -1)
    result['load_end'] = os.getloadavg()
    summaries = result['median_ms'] = {}
    for window in WINDOWS:
        summaries[window] = {}
        for mode in modes:
            runs = [r for r in result['rows'] if r['mode'] == mode and r['window'] == window and r['round'] >= 0]
            if runs:
                summaries[window][mode] = {key: statistics.median(row[key]/1e6 for row in runs)
                                             for key in ('wall_ns', 'early_ns', 'serial_ns', 'predecessor_ns', *FIELDS[4:]) if key in runs[0]}
                if 'packet' in runs[0]:
                    summaries[window][mode].update({key: statistics.median(row['packet'][key]/1e6 for row in runs)
                                                    for key in PACKET if key.endswith('_ns')})
    result['paired_wall_median_ms'] = paired_wall(result['rows'])
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
