#!/usr/bin/env python3
"""Enable prepare's root timeline in a diagnostic run."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-root-trace', action='store_true')")
needle = """            if args.prepare_origins:
                assert args.only == 'audit-second' and args.stream_callee == 1028544"""
assert source.count(needle) == 1
source = source.replace(needle, """            if args.prepare_root_trace:
                assert args.prepare_origins
                e['GOOSE_NATIVE_PREPARE_ROOT_TRACE'] = '1'
""" + needle)
args.output.write_text(source)
