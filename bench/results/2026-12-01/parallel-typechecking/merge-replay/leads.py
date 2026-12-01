#!/usr/bin/env python3
"""Compare packet publication with receiver demand in both cold replay arms."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import runpy
from statistics import median


def collect(trace):
    runs = {}
    seen, sends, demands = {}, {}, {}
    reading = False
    with gzip.open(trace, 'rt') as raw:
        for line in raw:
            parts = line.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == 'RUN':
                arm = parts[1]
                reading = arm.startswith('install-replay')
                if reading:
                    seen = {}
                    sends, demands = {}, {}
                    runs[arm, int(parts[4])] = (sends, demands)
            elif not reading:
                continue
            elif tag == 'LIVE_BATCH_FRAME':
                seen[int(parts[1])] = int(parts[2])
            elif tag == 'LIVE_REVERSE_TYPED_SEND' and parts[1] == '0':
                body = seen[0]
                assert body not in sends
                sends[body] = int(parts[3])
            elif tag == 'LIVE_REVERSE_TYPED_DEMAND':
                body = seen[1]
                assert body not in demands
                demands[body] = tuple(map(int, parts[1:3]))
    return runs


def summary(runs, estimate):
    baseline, candidate = ('install-replay', 'install-replay+combined')
    rounds = sorted(i for arm, i in runs if arm == baseline)
    assert rounds == sorted(i for arm, i in runs if arm == candidate)
    by_arm, paired = {}, []
    for arm in (baseline, candidate):
        late, lead_medians = Counter(), []
        for i in rounds:
            sends, demands = runs[arm, i]
            assert set(demands) == set(sends) and len(demands) == 17
            for body, (demanded, observed_send) in demands.items():
                assert not observed_send or observed_send == sends[body]
                if not observed_send:
                    assert sends[body] > demanded
                    late[body] += 1
            lead_medians.append(median(demanded - sends[body] for body, (demanded, _) in demands.items()))
        by_arm[arm] = dict(late=sum(late.values()), late_by_body=dict(sorted(late.items())),
                           median_lead_ms=median(lead_medians)/1e6)
        paired.append(lead_medians)
    changes = [b - a for a, b in zip(*paired, strict=True)]
    return dict(by_arm=by_arm, candidate_minus_baseline=estimate(changes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('replay_evaluator', type=Path)
    parser.add_argument('trace', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    estimate = runpy.run_path(str(args.replay_evaluator))['estimate']
    args.output.write_text(json.dumps(summary(collect(args.trace), estimate), indent=2) + '\n')


if __name__ == '__main__':
    main()
