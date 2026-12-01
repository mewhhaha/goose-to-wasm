#!/usr/bin/env python3
"""Run the continuing complete worker against the ordinary prepare check."""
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


needle = """p.add_argument('--prefix-trace', action='store_true')"""
replace(needle, needle + "\np.add_argument('--continue-prepare', action='store_true')")
needle = """        if regular != 'ordinary':
            e.update(worker, GOOSE_NATIVE_STATE"""
replace(needle, """        if args.continue_prepare and regular == 'install':
            assert not args.prepare_install and args.stream_callee == 1037136 and dual
            e['GOOSE_NATIVE_CONTINUE_PREPARE'] = '1'
""" + needle)
needle = """        if args.direct_first and regular != 'ordinary':
            replica_ok"""
replace(needle, """        if args.continue_prepare and regular == 'install':
            replica_ok = replica_ok and sum(line.startswith(b'LIVE_CONTINUE_READY ')
                                            for line in lines) == 1
""" + needle)
args.output.write_text(source)
