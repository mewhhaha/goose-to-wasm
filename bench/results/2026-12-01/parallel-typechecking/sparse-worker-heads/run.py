#!/usr/bin/env python3
"""Add a same-binary dense versus sparse workers comparison."""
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


needle = "p.add_argument('--index-bounds', action='store_true')"
replace(needle, needle + """
p.add_argument('--sparse-heads', action='store_true')
p.add_argument('--compare-sparse-heads', action='store_true')""")
needle = "        index_encode = args.index_encode or name.endswith('-index-encode')"
replace(needle, """        sparse_heads = args.sparse_heads or name.endswith('-sparse-heads')
        name = name.removesuffix('-sparse-heads')
""" + needle)
replace("        index_bounds = index_encode or args.index_bounds",
        "        index_bounds = sparse_heads or index_encode or args.index_bounds")
replace("""                if index_encode:
                    e['GOOSE_NATIVE_BODY_INDEX_ENCODE'] = '1'""",
        """                if index_encode:
                    e['GOOSE_NATIVE_BODY_INDEX_ENCODE'] = '1'
                if sparse_heads:
                    e['GOOSE_NATIVE_SPARSE_HEADS'] = '1'""")
needle = "        if index_encode and regular != 'ordinary' and not args.expect_sparse_reject:"
replace(needle, """        if sparse_heads and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sum(line.startswith(b'LIVE_SPARSE_WORKER_HEADS ') for line in lines)
            replica_ok = replica_ok and markers == 4
""" + needle)
needle = """    if args.compare_index_encode:
        modes.append('install-index-encode')"""
replace(needle, needle + """
    if args.compare_sparse_heads:
        modes.append('install-sparse-heads')""")
args.output.write_text(source)
