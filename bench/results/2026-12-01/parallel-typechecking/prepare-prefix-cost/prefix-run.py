#!/usr/bin/env python3
"""Enable coordinator phase markers in paired cold runs."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

needle = """p.add_argument('--serial-spans', action='store_true')"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
p.add_argument('--prefix-trace', action='store_true')
p.add_argument('--alternate-launch-plan', type=Path)
""")
needle = """        if args.serial_spans and regular == 'ordinary':"""
assert source.count(needle) == 1
source = source.replace(needle, """        if args.prefix_trace:
            assert args.serial_spans
            e['GOOSE_NATIVE_PREFIX_TRACE'] = '1'
""" + needle)
needle = """        shard_copy = args.shard_mirror_copy or name.endswith('-sharded')"""
assert source.count(needle) == 1
source = source.replace(needle, """        alternate = name.endswith('-alternate')
        name = name.removesuffix('-alternate')
""" + needle)
needle = """        name, gate, wait = name.partition('-window-gate-')"""
assert source.count(needle) == 1
source = source.replace(needle, """        if alternate:
            assert args.alternate_launch_plan and args.shard_mirror_copy and snapshot_hybrid
            snapshot = args.alternate_launch_plan
""" + needle)
needle = """    modes = ['ordinary', 'install']"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
    if args.alternate_launch_plan:
        assert args.no_proof and not args.only
        modes.append('install-alternate')""")
args.output.write_text(source)
