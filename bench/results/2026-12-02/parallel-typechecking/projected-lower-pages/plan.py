#!/usr/bin/env python3
"""Give lower-only coordinator writes a separate immutable backing file."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy


TRACE = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'compile-snapshot' / 'plan.py'))


def bridge(pages, unavailable, gap):
    ordered = sorted(pages)
    if not ordered:
        return set()
    covered = {ordered[0]}
    for first, last in zip(ordered, ordered[1:]):
        extra = range(first + 1, last)
        if len(extra) <= gap and not unavailable.intersection(extra):
            covered.update(extra)
        covered.add(last)
    return covered


def plan(compile_path, lower_path, gap):
    union, _ = TRACE['analyze']((compile_path, lower_path), 16, False)
    holes = defaultdict(set)
    for table, _, _, _, first, end in union:
        holes[table].update(range(first, end))
    compile_trace, lower_trace = (TRACE['load'](path) for path in (compile_path, lower_path))
    plan_rows, table_report = [], []
    for table, lower in sorted(lower_trace['W'].items()):
        compile_pages = compile_trace['W'][table].accessed
        parent = lower_trace['P'][table].written | compile_trace['P'][table].written
        chosen = (lower.accessed & parent) - compile_pages
        copied = bridge(chosen, compile_pages, gap)
        holes[table].update(copied)
        ranges = sorted((first, end, 0) for first, end in TRACE['intervals'](holes[table] - copied))
        copies = [(first, end, 1) for first, end in TRACE['intervals'](copied)]
        layout = (table, lower.pages, lower.rows, lower.width)
        plan_rows.extend(layout + item for item in sorted(ranges + copies))
        if holes[table]:
            table_report.append(dict(table=table, omitted_pages=len(holes[table]),
                                     omitted_ranges=len(list(TRACE['intervals'](holes[table]))),
                                     copied_ranges=len(copies), copied_pages=len(copied),
                                     copied_bytes=lower.page * len(copied),
                                     covered_coordinator_writes=len(holes[table] & parent),
                                     lower_only_coordinator_writes=len(chosen)))
    return plan_rows, dict(maximum_gap_pages=gap, tables=table_report,
                           total={key: sum(row[key] for row in table_report)
                                  for key in table_report[0] if key != 'table'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compile_trace', type=Path)
    parser.add_argument('lower_trace', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--gap', type=int, default=7)
    args = parser.parse_args()
    if args.gap < 0:
        parser.error('--gap must be nonnegative')
    rows, report = plan(args.compile_trace, args.lower_trace, args.gap)
    args.out.write_text(''.join(' '.join(map(str, row)) + '\n' for row in rows))
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(report['total'])


if __name__ == '__main__':
    main()
