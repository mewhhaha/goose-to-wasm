#!/usr/bin/env python3
"""Compare already backed arena pages with the guarded copied image."""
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


replace("args = p.parse_args()", """p.add_argument('--arena', action='store_true')
p.add_argument('--compare-arena', action='store_true')
p.add_argument('--arena-plan', type=Path)
p.add_argument('--expect-arena-copy', action='store_true')
args = p.parse_args()
assert not (args.arena or args.compare_arena) or args.dual_hybrid_plan
assert not args.expect_arena_copy or (args.arena and args.arena_plan)""")
replace("        mirror_guards = args.mirror_guards",
        """        arena = args.arena or name.endswith('-arena')
        name = name.removesuffix('-arena')
        mirror_guards = args.mirror_guards""")
replace("                assert dual and not prelude\n                e['GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN']",
        """                assert dual and not prelude
                if arena:
                    e['GOOSE_NATIVE_LIVE_ARENAS'] = str((args.arena_plan or snapshot).resolve())
                e['GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN']""")
replace("        if mirror_guards and regular != 'ordinary' and not args.expect_sparse_reject:",
        """        if arena and regular != 'ordinary':
            borrowed = any(line.startswith(b'LIVE_ARENA_BORROW ') for line in lines)
            private = any(line.startswith(b'LIVE_ARENA_PRIVATE ') for line in lines)
            replica_ok = replica_ok and private and borrowed != args.expect_arena_copy
            if borrowed:
                replica_ok = replica_ok and b'LIVE_HYBRID_COPIED 0\\n' in lines
        if mirror_guards and regular != 'ordinary' and not args.expect_sparse_reject and (
                not arena or args.expect_arena_copy):""")
replace("    if args.compare_body_publication:\n        modes", """    if args.compare_arena:
        modes.append('install-arena')
    if args.compare_body_publication:
        modes""")
args.output.write_text(source)
