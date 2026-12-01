#!/usr/bin/env python3
"""Add a matched test of inherited kernel guards."""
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


before("args = p.parse_args()", """p.add_argument('--mirror-guards', action='store_true')
p.add_argument('--compare-mirror-guards', action='store_true')
""")
before("assert not (args.mirror_pages", """assert not (args.mirror_guards or args.compare_mirror_guards) or args.dual_hybrid_plan
""")
before("        mirror_pages = ", """        mirror_guards = args.mirror_guards or name.endswith('-mirror-guards')
        if name.endswith('-mirror-guards'):
            name = name.removesuffix('-mirror-guards') + '-mirror-pages'
""")
before("                if mirror_pages:", """                if mirror_guards:
                    e['GOOSE_NATIVE_LAUNCH_MIRROR_GUARDS'] = '1'
""")
before("        if pack_split and regular", """        if mirror_guards and regular != 'ordinary' and not args.expect_sparse_reject:
            markers = sum(line.startswith(b'LIVE_REPLICA_GUARD early ') for line in lines)
            replica_ok = replica_ok and markers == 2
""")
before("    if args.compare_body_publication:\n        modes", """    if args.compare_mirror_guards:
        modes.append('install-mirror-guards')
""")
args.output.write_text(source)
