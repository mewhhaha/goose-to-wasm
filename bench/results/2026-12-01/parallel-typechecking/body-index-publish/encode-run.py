#!/usr/bin/env python3
"""Time the async index encoder with the same ordered publisher."""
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


replace("args = p.parse_args()", """p.add_argument('--index-encode', action='store_true')
p.add_argument('--compare-index-encode', action='store_true')
args = p.parse_args()
assert not (args.index_encode or args.compare_index_encode) or args.dual""")
replace("        index_bounds = args.index_bounds", """        index_encode = args.index_encode or name.endswith('-index-encode')
        name = name.removesuffix('-index-encode')
        index_bounds = index_encode or args.index_bounds""")
replace("""                if index_bounds:
                    e['GOOSE_NATIVE_BODY_INDEX_BOUNDS'] = '1'""",
        """                if index_bounds:
                    e['GOOSE_NATIVE_BODY_INDEX_BOUNDS'] = '1'
                if index_encode:
                    e['GOOSE_NATIVE_BODY_INDEX_ENCODE'] = '1'""")
replace("        if pack_split and regular", """        if index_encode and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sum(line.startswith(b'LIVE_BODY_INDEX_ENCODE ') for line in lines)
            replica_ok = replica_ok and markers == (2 if jobs > 2 else 0)
        if pack_split and regular""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_index_encode:
        modes.append('install-index-encode')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
