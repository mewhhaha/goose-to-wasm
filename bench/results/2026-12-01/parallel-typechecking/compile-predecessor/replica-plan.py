#!/usr/bin/env python3
"""Select launch regions from the worker and coordinator's recorded page ranges."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('trace', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--additional-trace', action='append', type=Path, default=[])
p.add_argument('--tables', type=int, nargs='+')
p.add_argument('--min-writes-per-window', type=int, default=1)
p.add_argument('--tracking-granule', type=int, default=4)
args = p.parse_args()
access = defaultdict(set)
dirty = defaultdict(set)
sizes = {}
for path in [args.trace, *args.additional_trace]:
    for line in gzip.open(path, 'rt'):
        words = line.split()
        if not words:
            continue
        tag, *fields = words
        if tag == 'LIVE_DUAL_ACCESS':
            side, table, first, last, _ = map(int, fields)
            assert side == 0
            access[table].update(range(first, last))
        elif tag == 'LIVE_DUAL_ACCESS_TABLE':
            side, table, pages = map(int, fields)
            assert side == 0
            previous = sizes.setdefault(table, pages)
            assert previous == pages, (table, previous, pages)
        elif tag == 'LIVE_ORDERED_WRITE':
            table, first, last = map(int, fields)
            dirty[table].update(range(first, last))
assert sizes and any(dirty.values())


def intervals(pages):
    first = previous = None
    for page in sorted(pages):
        if previous is None or page != previous + 1:
            if previous is not None:
                yield first, previous + 1
            first = page
        previous = page
    if previous is not None:
        yield first, previous + 1


records = []
with args.output.open('w') as out:
    for table, count in sorted(sizes.items()):
        if args.tables is not None and table not in args.tables:
            continue
        granule = args.tracking_granule
        reads = {neighbor for page in access[table]
                 for neighbor in range(page // granule * granule,
                                       min(count, (page // granule + 1) * granule))}
        writes = {page for page in dirty[table] if page < count}
        assert all(0 <= page < count for page in reads)
        histogram = defaultdict(int)
        for page in writes:
            histogram[page // 512] += 1
        windows = {range_id for range_id, n in histogram.items() if n >= args.min_writes_per_window}
        selected = {page for page in writes if page // 512 in windows}
        if not selected or (args.tables is None and len(selected) < 64):
            continue
        records.append(dict(table=table, pages=count, accessed=len(reads), writes=len(writes),
                            copied_window_writes=len(selected), windows=len(windows)))
        print('T', table, count, file=out)
        for first, last in intervals(reads):
            print('R', first, last, file=out)
        for first, last in intervals(selected):
            print('W', first, last, file=out)
assert records
args.output.with_suffix('.json').write_text(json.dumps(records, indent=2) + '\n')
