#!/usr/bin/env python3
"""Check the frozen inherited-node footprint and its relative relocation."""
import argparse
import json
from pathlib import Path
import runpy
import struct

read = runpy.run_path(str(Path(__file__).with_name('write-metrics.py')))['read']
DOMAINS = ('tokens', None, None, 'tokens', 'nodes', 'nodes', 'nodes', 'nodes',
           'nodes', 'nodes', 'types', 'symbols', 'scopes', 'nodes')


def compare(prefix):
    source, receiver = [read(Path(f'{prefix}.{side}')) for side in ('prepare', 'complete')]
    before, after = [worker.tables[4].writes for worker in (source, receiver)]
    assert before.keys() == after.keys()
    exact_entry = exact_result = relocated = 0
    for i, (entry, output) in before.items():
        assert i < min(source.spans['nodes'][0], receiver.spans['nodes'][0])
        entry_expected, output_expected = after[i]
        exact_entry += entry == entry_expected
        exact_result += output == output_expected
        fields = struct.unpack('<qq12i', output)
        moved = list(fields)
        for column, domain in enumerate(DOMAINS):
            if domain is None:
                continue
            _, lo, hi = source.spans[domain]
            if lo <= fields[column] < hi:
                moved[column] += receiver.spans[domain][1] - lo
        relocated += struct.pack('<qq12i', *moved) == output_expected
    return dict(run=prefix.name, rows=len(before), exact_entry=exact_entry,
                exact_result=exact_result, relocated=relocated), sorted(before)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scope', type=Path)
    parser.add_argument('summary', type=Path)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    proven = [compare(prefix) for prefix in args.runs]
    scope = proven[0][1]
    assert all(ids == scope and run['rows'] == run['exact_entry'] == run['relocated']
               for run, ids in proven)
    args.scope.write_text(''.join(f'{i}\n' for i in scope))
    args.summary.write_text(json.dumps([run for run, _ in proven], indent=2) + '\n')


if __name__ == '__main__':
    main()
