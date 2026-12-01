#!/usr/bin/env python3
"""Attribute exclusive prepare body time to matches from the complete tape."""
import argparse
import gzip
import json
from pathlib import Path
import statistics

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('output', type=Path)
p.add_argument('traces', type=Path, nargs='+')
args = p.parse_args()


def measure(path):
    worker, complete, paired = {}, {}, {}
    after_complete = False
    with gzip.open(path, 'rt') as raw:
        for line in raw:
            if line.startswith('LIVE_STREAM_ACCEPT 1 1037136 1'):
                after_complete = True
            if not after_complete:
                continue
            if line.startswith('LIVE_OVERLAP_BODY '):
                leading, filename, name = line.rstrip('\n').split('\t')
                _, role, index, function, began, ended, _, _, number = leading.split()
                if role in ('second', 'complete'):
                    tape = worker if role == 'second' else complete
                    tape[int(index)] = dict(index=int(index), function=int(function),
                                            began=int(began), ended=int(ended),
                                            file=filename, line=int(number), name=name)
            if line.startswith('LIVE_COMPLETE_OVERLAP '):
                _, earlier, later = line.split()
                paired[int(later)] = int(earlier)
    assert paired and all(i in worker and e in complete for i,e in paired.items())
    stack = []
    for row in sorted(worker.values(), key=lambda row: (row['began'], -row['ended'])):
        length = row['ended'] - row['began']
        assert length >= 0
        row['exclusive_ns'] = length
        while stack and stack[-1]['ended'] <= row['began']:
            stack.pop()
        if stack:
            assert row['ended'] <= stack[-1]['ended'], (row, stack[-1])
            stack[-1]['exclusive_ns'] -= length
        stack.append(row)
    assert all(row['exclusive_ns'] >= 0 for row in worker.values())
    measured = sorted((worker[i] for i in paired), key=lambda row: -row['exclusive_ns'])
    for row in measured:
        prior = complete[paired[row['index']]]
        row['complete_function'] = prior['function']
        row['complete_end_minus_prepare_start_ns'] = prior['ended'] - row['began']
    ready = [row for row in measured if row['complete_end_minus_prepare_start_ns'] <= 0]
    return dict(trace=path.name, total_bodies=len(worker), matched_bodies=len(measured),
                exclusive_ns=sum(row['exclusive_ns'] for row in worker.values()),
                matched_exclusive_ns=sum(row['exclusive_ns'] for row in measured),
                ready_bodies=len(ready), ready_exclusive_ns=sum(row['exclusive_ns'] for row in ready),
                top_matches=measured[:10], top_ready=ready[:10])


samples = [measure(path) for path in args.traces]
summary = {name: statistics.median(row[name] for row in samples)
           for name in ('total_bodies', 'matched_bodies', 'exclusive_ns', 'matched_exclusive_ns',
                        'ready_bodies', 'ready_exclusive_ns')}
args.output.write_text(json.dumps(dict(summary=summary, samples=samples), indent=2) + '\n')
