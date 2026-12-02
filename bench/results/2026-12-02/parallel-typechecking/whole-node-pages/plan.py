#!/usr/bin/env python3
"""Select aligned node windows and project only worker-touched pages."""
import argparse
import json
from pathlib import Path
import runpy


TRACE = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'compile-snapshot' / 'plan.py'))
NODE_TABLE = 4
HUGE = 2 * 1024 * 1024


def make_plan(trace, alignment, maximum_reads, minimum_writes):
    lanes = TRACE['load'](trace)
    parent, worker = (lanes[side][NODE_TABLE] for side in ('P', 'W'))
    geometry = (parent.page, parent.pages, parent.rows, parent.width)
    assert geometry == (worker.page, worker.pages, worker.rows, worker.width)
    assert 0 <= alignment < HUGE and alignment % parent.page == 0 and HUGE % parent.page == 0
    group = HUGE // parent.page
    start = (-alignment // parent.page) % group
    windows, copied, omitted = [], set(), set()
    for first in range(start, parent.pages - group + 1, group):
        span = range(first, first + group)
        reads = worker.accessed.intersection(span)
        writes = parent.written.intersection(span)
        if len(reads) <= maximum_reads and len(writes) >= minimum_writes:
            windows.append(dict(first=first, end=span.stop, copies=len(reads), writes=len(writes)))
            copied.update(reads)
            omitted.update(span)
    omit_ranges = list(TRACE['intervals'](omitted))
    copy_ranges = list(TRACE['intervals'](copied))
    plan_rows = [geometry + (alignment,)] + [(0, a, b) for a,b in omit_ranges] + [(1, a, b) for a,b in copy_ranges]
    result = dict(geometry=geometry, alignment=alignment, maximum_reads=maximum_reads, minimum_writes=minimum_writes,
                  windows=windows, omitted_pages=len(omitted), omitted_ranges=len(omit_ranges),
                  copied_pages=len(copied), copied_ranges=len(copy_ranges), copied_bytes=len(copied) * parent.page,
                  covered_parent_writes=len(omitted & parent.written), total_parent_writes=len(parent.written))
    return plan_rows, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--alignment', type=int, required=True)
    parser.add_argument('--max-reads', type=int, default=16)
    parser.add_argument('--min-writes', type=int, default=8)
    args = parser.parse_args()
    rows, report = make_plan(args.trace, args.alignment, args.max_reads, args.min_writes)
    args.out.write_text(''.join(' '.join(map(str, row)) + '\n' for row in rows))
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print({key: value for key, value in report.items() if key != 'windows'})


if __name__ == '__main__':
    main()
