#!/usr/bin/env python3
"""Exercise sharded launch preparation in proof and timing runs."""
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


needle = """p.add_argument('--compare-durable', action='store_true')"""
replace(needle, needle + """
p.add_argument('--shard-mirror-copy', action='store_true')
p.add_argument('--compare-mirror-copy', action='store_true')""")
needle = """if args.compare_durable:
    assert args.prepare_install"""
replace(needle, """if args.compare_mirror_copy:
    assert args.compare_durable and not args.shard_mirror_copy
if args.shard_mirror_copy:
    assert args.dual_hybrid_plan and args.mirror_guards and args.mirror_pages
""" + needle)
needle = """        mirror_guards = args.mirror_guards or name.endswith('-mirror-guards')"""
replace(needle, """        shard_copy = args.shard_mirror_copy or name.endswith('-sharded')
        name = name.removesuffix('-sharded')
""" + needle)
needle = """            if mirror:
                e['GOOSE_NATIVE_LAUNCH_MIRROR'] = '1'"""
replace(needle, """            if shard_copy:
                assert mirror and snapshot
                e['GOOSE_NATIVE_SHARD_MIRROR_COPY'] = '1'
""" + needle)
needle = """        if mirror_guards and regular != 'ordinary' and not args.expect_sparse_reject and ("""
replace(needle, """        if shard_copy and regular != 'ordinary' and jobs > 1:
            replica_ok = replica_ok and any(line.startswith(b'LIVE_MIRROR_COPY 1 ') for line in lines)
""" + needle)
needle = """    if args.compare_durable:
        modes.append('install-dual-hybrid-mirror-guards')"""
replace(needle, needle + """
    if args.compare_mirror_copy:
        modes.append('install-dual-hybrid-mirror-guards-sharded')""")
args.output.write_text(source)
