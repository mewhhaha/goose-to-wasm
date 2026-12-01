#!/usr/bin/env python3
"""Extract the stable specialization inputs from a donor trace."""
import argparse
import gzip
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('copy', type=Path)
p.add_argument('prefix', type=Path)
args = p.parse_args()
producers = {}
with gzip.open(args.trace, 'rt') as raw:
    for line in raw:
        words = line.split()
        if words[:1] != ['LIVE_ROOT_PRODUCER']:
            continue
        _, root_list, _, root, decl, token, count, type_limit, param, value, literal = words
        assert count == '1' and literal == '0' and 0 <= int(value) < int(type_limit), line
        by_root = producers.setdefault(root_list, {})
        assert root not in by_root, line
        by_root[root] = (decl, token, param, value)

copy = producers['-4827']
prefix = producers['-3322']
assert list(copy) == ['4765'] and len(prefix) == 38
args.copy.write_text(':'.join(copy['4765']) + '\n')
args.prefix.write_text(''.join(' '.join(producer) + '\n' for producer in prefix.values()))
