#!/usr/bin/env python3
"""Measure compressed append publication with matching checker inputs."""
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


replace("args = p.parse_args()", """p.add_argument('--index-tails', action='store_true')
p.add_argument('--compare-index-tails', action='store_true')
args = p.parse_args()
assert not (args.index_tails or args.compare_index_tails) or args.dual""")
replace("        mirror_guards = args.mirror_guards", """        index_tails = args.index_tails or name.endswith('-index-tails')
        name = name.removesuffix('-index-tails')
        mirror_guards = args.mirror_guards""")
replace("            if body_publication:", """            if index_tails:
                e['GOOSE_NATIVE_BODY_INDEX_TAILS'] = '1'
            if body_publication:""")
replace("        if pack_split and regular", """        if index_tails and regular != 'ordinary' and not args.expect_sparse_reject:
            counts = [line.split()[1:] for line in lines if line.startswith(b'LIVE_BODY_INDEX_TAIL ')]
            replica_ok = replica_ok and sum(int(row[0]) == 37 for row in counts) == 2
        if pack_split and regular""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_index_tails:
        modes.append('install-index-tails')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
