#!/usr/bin/env python3
"""Summarize body handoff costs and paired cold compilation."""
import json
from pathlib import Path
import runpy
from statistics import median
import sys


paired_stats = runpy.run_path(str(Path(__file__).parents[1] / 'prepare-at-demand' / 'summarize.py'))['paired_stats']


def median_ms(values):
    return round(median(values) / 1e6, 3)


proof = json.loads(Path(sys.argv[1]).read_text())['rows']
cold = json.loads(Path(sys.argv[2]).read_text())['rows']
assert all(row['match'] for row in proof + cold)
specializations = {row['specializations'] for row in proof}
assert len(specializations) == 1 and None not in specializations
call_proof = [row for row in proof if row['mode'] == 'calls']
body = [row['resumed'][0] for row in call_proof]
expected = [632209, 1077398, 633017, 633052, 633966, 1080482, 634403, 634406]
assert all([call[1] for call in row['calls']] == expected for row in call_proof)
assert all(row['calls'][6][4:] == [661, 1544] and row['calls'][7][4:] == [1544, 1545]
           for row in call_proof)
whole = [row['resumed'][0] for row in proof if row['mode'] == 'whole']
timed = {}
for row in cold:
    timed.setdefault(row['mode'], {})[row['round']] = row['wall_ns']
ordinary = timed['ordinary']
out = {
    'proof': {
        'specialization_hash': next(iter(specializations)),
        'matches': len(proof),
        'modes': len({row['mode'] for row in proof}),
        'whole_worker_body_ms': median_ms(row[1] for row in whole),
        'resumed_worker_body_ms': median_ms(row[1] for row in body),
        'coordinator_calls_ms': median_ms(row[2] for row in body),
        'all_handoffs_ms': median_ms(row[3] - row[2] for row in body),
    },
    'cold': {
        arm: dict(wall_median_ms=median_ms(runs.values()),
                  vs_ordinary=paired_stats([(value - ordinary[index]) / 1e6
                                            for index, value in runs.items()]))
        for arm, runs in timed.items()
    },
}
print(json.dumps(out, indent=2))
