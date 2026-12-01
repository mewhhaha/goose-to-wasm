#!/usr/bin/env python3
"""Take an access sample before encoding, then compare both worker footprints."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
sub = parser.add_subparsers(dest='command', required=True)
sample = sub.add_parser('instrument')
sample.add_argument('source', type=Path)
sample.add_argument('output', type=Path)
report = sub.add_parser('summarize')
report.add_argument('trace', type=Path)
report.add_argument('output', type=Path)
args = parser.parse_args()

if args.command == 'instrument':
    source = args.source.read_text()
    anchor = '''            look_check(base, p, c, look_state.callee, check, look_state.result);
            native_finish(p, c);
            if (dual_access_probe) report_worker_access();'''
    replacement = '''            look_check(base, p, c, look_state.callee, check, look_state.result);
            if (dual_access_probe) {
                worker_access_stage = 4;
                report_worker_access();
                worker_access_stage = 0;
            }
            native_finish(p, c);
            if (dual_access_probe) report_worker_access();'''
    assert source.count(anchor) == 1
    args.output.write_text(source.replace(anchor, replacement))
else:
    runs = defaultdict(lambda: defaultdict(set))
    current = None
    with gzip.open(args.trace, 'rt') as trace:
        for line in trace:
            if line.startswith('RUN '):
                _, arm, jobs, kind, index = line.split()
                assert arm == 'inventory' and int(index) == -1
                current = (int(jobs), kind)
            elif line.startswith('LIVE_DUAL_ACCESS '):
                phase, table, first, end, _ = map(int, line.split()[1:])
                assert current and phase in (0, 4)
                runs[current][phase, table].update(range(first, end))
    assert len(runs) == 6
    combined = defaultdict(set)
    results = []
    for (jobs, kind), pages in sorted(runs.items()):
        tables = {table for _, table in pages}
        assert tables and all(pages[4, table] <= pages[0, table] for table in tables)
        results.append(dict(jobs=jobs, kind=kind,
                            checked=sum(len(pages[4, table]) for table in tables),
                            published=sum(len(pages[0, table]) for table in tables)))
        for key, seen in pages.items():
            combined[key].update(seen)
    union = [dict(table=table, checked=len(combined[4, table]), published=len(combined[0, table]))
             for table in sorted({table for _, table in combined})]
    args.output.write_text(json.dumps(dict(runs=results, combined=union), indent=2) + '\n')
