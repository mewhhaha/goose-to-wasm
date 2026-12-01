#!/usr/bin/env python3
"""Compare build times and checkpoint readiness for the root producer experiment."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('runs', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
data = json.loads(args.runs.read_text())
traces = {}
with gzip.open(args.runs.with_suffix('.log.gz'), 'rt') as raw:
    for line in raw:
        words = line.split()
        if words[:1] == ['RUN']:
            _, mode, jobs, kind, index = words
            trace = traces[mode, int(jobs), kind, int(index)] = defaultdict(list)
        elif words[:2] in (['LIVE_PREP_INPUT_WAIT', 'copy'], ['LIVE_PREP_INPUT_WAIT', 'prefix']):
            trace[words[1] + '_wait_ns'].append(int(words[4]) - int(words[2]))
        elif words[:1] == ['LIVE_ROOT_INPUT_RECEIVE']:
            trace['init_wait_ns'].append(int(words[1]))
        elif words[:1] in (['LIVE_EARLY_COPY_OFFER'], ['LIVE_EARLY_PREFIX_OFFER']):
            trace[words[0].removeprefix('LIVE_EARLY_').removesuffix('_OFFER').lower() + '_producer_ns'].append(
                int(words[2]) - int(words[1]))
        elif words[:1] in (['LIVE_EARLY_COPY_CERTIFIED'], ['LIVE_EARLY_PREFIX_CERTIFIED']):
            trace[words[0].removeprefix('LIVE_EARLY_').removesuffix('_CERTIFIED').lower() + '_certificate_ns'].append(
                int(words[1]))
        elif words[:1] in (['LIVE_EARLY_ROOT_CERTIFIED'], ['LIVE_CALLEE_REUSE']):
            trace[words[0]].append(int(words[1]))
        elif words[:1] == ['PEER_SLOT']:
            _, _, producer, _, reason, _, sent, requested, _, applied, *_ = words
            if reason == '0' and applied == '-1' and 0 < int(requested) < int(sent):
                trace['peer_shortfall_' + producer].append(int(sent) - int(requested))

runs = defaultdict(dict)
proof = []
for r in data['rows']:
    assert r['returncode'] == 0 and r['output'] == data['expected'][r['kind']], r
    assert r['warnings'] == data['expected']['warnings'], r
    arm, jobs, kind, index = r['arm'], r['jobs'], r['kind'], r['round']
    trace = traces[arm, jobs, kind, index]
    installed = r['checkpoints'] == [[0, 1028193, 1], [1, 1037136, 1], [2, 1028544, 1]]
    assert arm == 'ordinary' or not installed or sorted(trace['LIVE_EARLY_ROOT_CERTIFIED']) == [1028544, 1037136], r
    row = r | {'installed': installed, 'trace': dict(trace)}
    if index < 0:
        proof.append(dict(arm=arm, jobs=jobs, kind=kind, checkpoints=r['checkpoints'],
                          trace=dict(trace), output=r['output'], warnings=r['warnings']))
    else:
        runs[arm][index] = row

rng = random.Random(20261201)


def ms(ns):
    return round(ns / 1e6, 3)


def paired(first, second, field):
    assert first.keys() == second.keys()
    changes = [second[index][field] - first[index][field] for index in sorted(first)]
    samples = sorted(statistics.median(rng.choices(changes, k=len(changes))) for _ in range(10000))
    return dict(paired_ms=ms(statistics.median(changes)),
                wins=sum(change < 0 for change in changes),
                resampled_median_ms=[ms(samples[250]), ms(samples[9750])])


summary = {}
previous = 'ordinary'
for arm, rounds in runs.items():
    samples = list(rounds.values())
    result = dict(wall_ms=ms(statistics.median(row['wall_ns'] for row in samples)))
    result['cpu_pressure_permille'] = round(statistics.median(
        row['cpu_pressure_us'] * 1_000_000 / row['wall_ns'] for row in samples), 1)
    if arm != 'ordinary':
        accepted = [row for row in samples if row['installed']]
        result['installed'] = len(accepted)
        result['versus_ordinary'] = paired(runs['ordinary'], rounds, 'wall_ns')
        result['versus_previous'] = paired(runs[previous], rounds, 'wall_ns')
        result['prior_arm'] = previous
        result['reused_callees'] = Counter(str(target) for row in samples
                                          for target in row['trace'].get('LIVE_CALLEE_REUSE', []))
        shortfalls = defaultdict(list)
        for row in samples:
            for key, times in row['trace'].items():
                if key.startswith('peer_shortfall_'):
                    shortfalls[key.removeprefix('peer_shortfall_')].extend(times)
        result['late_callees'] = {target: dict(count=len(times), median_ms=ms(statistics.median(times)))
                                  for target, times in shortfalls.items()}
        for name in ('init_wait', 'copy_wait', 'prefix_wait', 'copy_producer', 'prefix_producer',
                     'copy_certificate', 'prefix_certificate'):
            measured = [max(row['trace'][name + '_ns']) for row in samples if row['trace'].get(name + '_ns')]
            if measured:
                result[name + '_ms'] = ms(statistics.median(measured))
                result[name + '_count'] = len(measured)
        if accepted:
            for i, stage in ((1, 'complete'), (2, 'prepare')):
                packets = [row['packets'][i] for row in accepted]
                result[stage + '_work_ms'] = ms(statistics.median(packet[-3] for packet in packets))
                result[stage + '_late_ms'] = ms(statistics.median(packet[-1] for packet in packets))
                result[stage + '_ready'] = sum(packet[-1] <= 0 for packet in packets)
    for field in ('pure_check_ns', 'lifetime_ns'):
        if field in samples[0]:
            phase = field.removesuffix('_ns')
            result[phase + '_ms'] = ms(statistics.median(row[field] for row in samples))
            if arm != 'ordinary':
                result[phase + '_versus_ordinary'] = paired(runs['ordinary'], rounds, field)
                result[phase + '_versus_previous'] = paired(runs[previous], rounds, field)
    summary[arm] = result
    previous = arm

args.output.write_text(json.dumps(dict(compiler=data['compiler'], expected=data['expected'],
                                       count=len(runs['ordinary']), summary=summary, proof=proof),
                                 indent=2) + '\n')
