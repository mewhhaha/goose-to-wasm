#!/usr/bin/env python3
"""Verify the installed lease with split worker mappings."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = "args = p.parse_args()"
assert source.count(point) == 1
source = source.replace(point, """p.add_argument('--split-worker-pages', action='store_true')
args = p.parse_args()
if args.split_worker_pages:
    assert args.build_capture == 'ordered-tails'""")
point = """                if build_capture == 'ordered-tails':
                    e['GOOSE_DELTA_SHARE_TAILS'] = '1'"""
assert source.count(point) == 1
source = source.replace(point, point + """
                    if args.split_worker_pages:
                        e['GOOSE_NATIVE_ALLOC_SPLIT_WORKER_PAGES'] = '1'""")
point = """                    build_ok = build_ok and any(line.startswith(b'LIVE_LOCAL_SHARED_BYTES ') for line in lines)"""
assert source.count(point) == 1
source = source.replace(point, point + """
                    if args.split_worker_pages:
                        build_ok = build_ok and any(line.startswith(b'LIVE_BUILD_SPLIT_MAPPINGS ') for line in lines)""")
args.output.write_text(source)
