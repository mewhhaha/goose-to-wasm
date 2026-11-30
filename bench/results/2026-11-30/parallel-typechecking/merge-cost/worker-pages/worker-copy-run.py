#!/usr/bin/env python3
"""Select direct remapping for the worker's hot table copies."""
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


replace('args = p.parse_args()', '''p.add_argument('--worker-copy', action='store_true')
args = p.parse_args()''')
replace("            if child_pages:\n                e['GOOSE_NATIVE_WORKER_PAGES'] = '1'", """            if child_pages or args.worker_copy:
                e['GOOSE_NATIVE_WORKER_PAGES'] = '1'
            if args.worker_copy:
                e['GOOSE_NATIVE_WORKER_COPY'] = '1'""")
args.output.write_text(s)
