#!/usr/bin/env python3
"""Keep the union of inherited pages used by the profiled checker worker."""
import argparse
from collections import defaultdict
import gzip
from itertools import groupby
import json
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('keep', type=Path)
parser.add_argument('result', type=Path)
parser.add_argument('traces', nargs='+', type=Path)
parser.add_argument('--minimum-span', type=int, default=1)
parser.add_argument('--writes', type=Path)
args = parser.parse_args()


def intervals(mask):
    start = 0
    for flag, group in groupby(mask):
        end = start + sum(1 for _ in group)
        yield flag, start, end
        start = end


page_size = page_count = None
profile = []
for path in args.traces:
    with gzip.open(path, 'rt') as log:
        samples = []
        for line in log:
            if line.startswith('RUN '):
                _, cut, index = line.split()
                counts = defaultdict(dict)
                samples.append((cut, int(index), counts))
            elif line.startswith('LIVE_ENGINE_LANE_NODE_SPAN '):
                _, phase, page, count = line.split()
                page, count = int(page), int(count)
                if page_size is None:
                    page_size, page_count = page, count
                assert (page, count) == (page_size, page_count)
                counts[phase]['mask'] = bytearray(count)
            elif line.startswith('LIVE_ENGINE_LANE_NODE_RANGE '):
                _, phase, begin, end, flag = line.split()
                begin, end, flag = int(begin), int(end), int(flag)
                counts[phase]['mask'][begin:end] = bytes([flag])*(end-begin)
        for cut,index,counts in samples:
            if cut != 'ordinary':
                assert counts.keys() == {'demand','returned','worker'}, (path, cut, index)
                profile.append((path.name, cut, index, counts))
assert profile
worker_union = set()
for _,_,_,counts in profile:
    worker_union.update(i for i, flag in enumerate(counts['worker']['mask']) if flag & 1)
keep = bytearray(i in worker_union for i in range(page_count))
for flag, begin, end in list(intervals(keep)):
    if not flag and end-begin < args.minimum_span:
        keep[begin:end] = b'\1'*(end-begin)
args.keep.write_bytes(keep)
if args.writes:
    written = bytearray(page_count)
    for _, _, _, counts in profile:
        for page, flags in enumerate(counts['returned']['mask']):
            if flags & 2:
                written[page] = 1
    args.writes.write_bytes(written)
report = dict(page_size=page_size, inherited_pages=page_count, worker_pages=len(worker_union),
              omitted_pages=keep.count(0), omitted_ranges=sum(not flag for flag,_,_ in intervals(keep)),
              minimum_span=args.minimum_span, rows=[])
for name, cut, index, counts in profile:
    record = dict(trace=name, cut=cut, round=index, phases={})
    for phase in ('worker','demand','returned'):
        pages = counts[phase]['mask']
        selected = {i for i,flag in enumerate(pages) if flag & (1 if phase=='worker' else 2)}
        record['phases'][phase] = dict(pages=len(selected), omitted=sum(not keep[i] for i in selected),
                                       absent_from_worker=len(selected-worker_union))
    report['rows'].append(record)
args.result.write_text(json.dumps(report,indent=2)+'\n')
