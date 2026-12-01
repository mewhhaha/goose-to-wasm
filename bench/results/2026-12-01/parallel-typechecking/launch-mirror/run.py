#!/usr/bin/env python3
"""Compare the worker launch mirror with the same binary's original tracker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def before(where, content):
    global source
    assert source.count(where) == 1, where
    source = source.replace(where, content + where)


before("args = p.parse_args()", """p.add_argument('--launch-mirror', action='store_true')
p.add_argument('--compare-mirror', action='store_true')
""")
before("assert not (args.pack_split", """assert not (args.launch_mirror or args.compare_mirror) or args.dual_hybrid_plan
""")
before("        pack_split = ", """        mirror = args.launch_mirror or name.endswith('-mirror')
        name = name.removesuffix('-mirror')
""")
before("            if body_publication:", """            if mirror:
                e['GOOSE_NATIVE_LAUNCH_MIRROR'] = '1'
""")
before("        if pack_split and regular", """        if mirror and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = [line for line in lines if line.startswith(b'LIVE_LAUNCH_MIRROR_TRACK ')]
            replica_ok = replica_ok and len(markers) == 2 and all(int(line.split()[1]) > 0 for line in markers)
""")
before("    if args.compare_body_publication:\n        modes", """    if args.compare_mirror:
        modes.append('install-mirror')
""")
args.output.write_text(source)
