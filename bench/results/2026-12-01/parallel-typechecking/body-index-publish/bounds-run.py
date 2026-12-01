#!/usr/bin/env python3
"""Compare cached relocation bounds with independent per-table scans."""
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


replace("args = p.parse_args()", """p.add_argument('--index-bounds', action='store_true')
p.add_argument('--compare-index-bounds', action='store_true')
args = p.parse_args()
assert not (args.index_bounds or args.compare_index_bounds) or args.dual""")
replace("        index_tails = args.index_tails", """        index_bounds = args.index_bounds or name.endswith('-index-bounds')
        name = name.removesuffix('-index-bounds')
        index_tails = index_bounds or args.index_tails""")
replace("""                e['GOOSE_NATIVE_BODY_INDEX_TAILS'] = '1'""",
        """                e['GOOSE_NATIVE_BODY_INDEX_TAILS'] = '1'
                if index_bounds:
                    e['GOOSE_NATIVE_BODY_INDEX_BOUNDS'] = '1'""")
replace("        if pack_split and regular", """        if index_bounds and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sum(line.startswith(b'LIVE_BODY_INDEX_BOUNDS ') for line in lines)
            replica_ok = replica_ok and markers == 2
        if pack_split and regular""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_index_bounds:
        modes.append('install-index-bounds')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
