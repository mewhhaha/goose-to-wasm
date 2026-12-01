#!/usr/bin/env python3
"""Measure page classification as an independent launch-mirror option."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("args = p.parse_args()", """p.add_argument('--mirror-pages', action='store_true')
p.add_argument('--compare-mirror-pages', action='store_true')
p.add_argument('--validate-mirror-pages', action='store_true')
args = p.parse_args()
assert not (args.mirror_pages or args.compare_mirror_pages) or args.dual_hybrid_plan
assert not args.validate_mirror_pages or args.mirror_pages""")
replace("        mirror = args.launch_mirror or name.endswith('-mirror')", """        mirror_pages = args.mirror_pages or name.endswith('-mirror-pages')
        name = name.removesuffix('-mirror-pages')
        mirror = mirror_pages or args.launch_mirror or name.endswith('-mirror')""")
replace("                e['GOOSE_NATIVE_LAUNCH_MIRROR'] = '1'", """                e['GOOSE_NATIVE_LAUNCH_MIRROR'] = '1'
                if mirror_pages:
                    e['GOOSE_NATIVE_LAUNCH_MIRROR_PAGES'] = '1'
                    if args.validate_mirror_pages:
                        e['GOOSE_NATIVE_LAUNCH_MIRROR_VALIDATE_PAGES'] = '1'""")
replace("        if pack_split and regular", """        if mirror_pages and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = [line for line in lines if line.startswith(b'LIVE_LAUNCH_MIRROR_FILE_PAGES ')]
            replica_ok = replica_ok and any(int(line.split()[2]) > 0 for line in markers)
        if pack_split and regular""")
replace("        modes.append('install-mirror')", """        modes.append('install-mirror')
    if args.compare_mirror_pages:
        modes.append('install-mirror-pages')""")
args.output.write_text(source)
