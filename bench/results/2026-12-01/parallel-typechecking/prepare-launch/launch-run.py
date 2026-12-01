#!/usr/bin/env python3
"""Compare guarded launch and inherited pages in the same process shape."""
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


needle = """p.add_argument('--prepare-install', action='store_true')"""
replace(needle, needle + """
p.add_argument('--compare-durable', action='store_true')""")
needle = """if args.prepare_install:
    assert args.stream_callee == 1028544"""
replace(needle, """if args.compare_durable:
    assert args.prepare_install and args.dual_hybrid_plan
    assert args.no_proof and not args.only
    assert not (args.launch_mirror or args.mirror_guards or args.mirror_pages)
""" + needle)
needle = """        elif not args.compare_dual_snapshots:"""
replace(needle, """        elif not args.compare_dual_snapshots and not args.compare_durable:""")
needle = """    modes = ['ordinary', 'install']"""
replace(needle, needle + """
    if args.compare_durable:
        modes.append('install-dual-hybrid-mirror-guards')""")
args.output.write_text(source)
