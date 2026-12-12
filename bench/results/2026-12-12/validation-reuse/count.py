"""Summarize serial diagnostic logs from probe.py and misses.py."""
from collections import Counter
import json
from pathlib import Path
import sys


def visits(path):
    targets, evaluated, scanned = set(), Counter(), set()
    counts = Counter()
    for line in path.read_text().splitlines():
        kind, *args = line.split()
        if kind == 'F':
            counts['class_calls'] += 1
            targets.add(args[0])
            evaluated[args[0]] += int(args[3])
        elif kind == 'B':
            counts['concrete_evaluations'] += 1
        elif kind == 'S':
            key = tuple(args[:6])
            counts['holder_queries'] += 1
        elif kind == 'M':
            counts['same_state_rescans'] += key in scanned
            scanned.add(key)
    counts['distinct_class_targets'] = len(targets)
    counts['evaluations_per_target'] = dict(Counter(evaluated.values()))
    return dict(counts)


def scans(path):
    counts, causes = Counter(), Counter()
    for line in path.read_text().splitlines():
        kind = line.split()[0]
        if kind in ('key', 'frame', 'local', 'global', 'future'):
            reason = kind
        elif kind == 'scan':
            causes[reason] += 1
        else:
            counts[kind] += 1
    assert counts['end'] == sum(causes.values())
    return dict(counts, scans_by_first_mismatch=causes)


if __name__ == '__main__':
    probe, base, candidate = map(Path, sys.argv[1:])
    print(json.dumps(dict(profile=visits(probe), base=scans(base), reuse=scans(candidate)), indent=2))
