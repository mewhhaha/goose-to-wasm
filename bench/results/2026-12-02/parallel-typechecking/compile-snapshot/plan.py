#!/usr/bin/env python3
"""Select guarded inherited ranges from matched parent and worker page traces."""
import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import gzip
from itertools import groupby
import json
from pathlib import Path


@dataclass
class Table:
    page: int
    pages: int
    rows: int
    width: int
    accessed: set = field(default_factory=set)
    written: set = field(default_factory=set)


def load(path):
    sides = defaultdict(dict)
    shared = False
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            event, *args = line.split()
            if event == 'LOWER_SHARED_FORK':
                shared = True
            elif event == 'LOWER_COW_TABLE':
                side, index, *shape = args
                sides[side][int(index)] = Table(*map(int, shape))
            elif event == 'LOWER_COW_RANGE':
                side, index, first, end, flags = args
                table = sides[side][int(index)]
                span = range(int(first), int(end))
                assert 0 <= span.start < span.stop <= table.pages
                table.accessed.update(span)
                if int(flags) & 2:
                    table.written.update(span)
    assert sides['P'] and sides['P'].keys() == sides['W'].keys()
    if shared:
        assert sides['L'].keys() == sides['W'].keys()
        for index, lower in sides['L'].items():
            compile_worker = sides['W'][index]
            assert (compile_worker.page, compile_worker.pages, compile_worker.rows, compile_worker.width) == (
                lower.page, lower.pages, lower.rows, lower.width)
            compile_worker.accessed.update(lower.accessed)
            compile_worker.written.update(lower.written)
    return sides


def intervals(pages):
    for _, run in groupby(enumerate(sorted(pages)), key=lambda entry: entry[1] - entry[0]):
        _, first = next(run)
        end = first + 1
        for _, page in run:
            end = page + 1
        yield first, end


def analyze(paths, granule, include_unwritten):
    traces = [load(path) for path in paths]
    result, plan = [], []
    for table_id, layout in sorted(traces[0]['P'].items()):
        sample = [(row['P'][table_id], row['W'][table_id]) for row in traces]
        shape = layout.page, layout.pages, layout.rows, layout.width
        assert all((part.page, part.pages, part.rows, part.width) == shape for lane in sample for part in lane)
        worker = set.union(*(part.accessed for _, part in sample))
        parent = set.union(*(part.written for part, _ in sample))
        candidates = set()
        for first in range(0, layout.pages - granule + 1, granule):
            pages = range(first, first + granule)
            if not worker.intersection(pages):
                candidates.update(pages)
        selected = [(first, end) for first, end in intervals(candidates)
                    if include_unwritten or parent.intersection(range(first, end))]
        omitted = {page for first, end in selected for page in range(first, end)}
        plan.extend((table_id, layout.pages, layout.rows, layout.width, first, end) for first, end in selected)
        result.append(dict(table=table_id, bytes=layout.page * layout.pages, pages=layout.pages,
                           worker=len(worker), parent_writes=len(parent), parent_only=len(parent - worker),
                           omitted=len(omitted), avoided=len(parent & omitted), ranges=len(selected)))
        if len(sample) == 2:
            first, second = (part.accessed for _, part in sample)
            result[-1].update(parent_writes_seen_only_by_first=len((parent & first) - second),
                              parent_writes_seen_only_by_second=len((parent & second) - first),
                              parent_writes_seen_by_both=len(parent & first & second))
    return plan, dict(granule=granule, include_unwritten=include_unwritten, traces=[p.name for p in paths], tables=result,
                      total={name: sum(row[name] for row in result) for name in result[0] if name != 'table'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('trace', nargs='+', type=Path)
    parser.add_argument('--granule', type=int, default=1)
    parser.add_argument('--include-unwritten', action='store_true')
    args = parser.parse_args()
    assert args.granule > 0
    rows, report = analyze(args.trace, args.granule, args.include_unwritten)
    args.plan.write_text(''.join(' '.join(map(str, row)) + '\n' for row in rows))
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(report['total'])


if __name__ == '__main__':
    main()
