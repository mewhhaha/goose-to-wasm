#!/usr/bin/env python3
"""Compare child-side page preparation with the coordinator-side repair."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('args = p.parse_args()', '''p.add_argument('--worker-pages', action='store_true')
p.add_argument('--compare-worker-pages', action='store_true')
args = p.parse_args()''')
replace("        name, _, scheduling = name.partition('-schedule-')", """        child_pages = args.worker_pages or name.endswith('-pages-worker')
        name = name.removesuffix('-pages-worker')
        name, _, scheduling = name.partition('-schedule-')""")
replace('            if private:\n', """            if child_pages:
                e['GOOSE_NATIVE_WORKER_PAGES'] = '1'
            if private:
""")
replace("    modes.extend(f'install-dual-schedule-", """    if args.compare_worker_pages:
        modes.append('install-dual-pages-worker')
    modes.extend(f'install-dual-schedule-""")
replace('        for cap, nice in args.schedule:', """        if args.compare_worker_pages:
            run('audit-second-dual-pages-worker', 8, 'wasm', -1)
        for cap, nice in args.schedule:""")
args.output.write_text(s)
