#!/usr/bin/env python3
"""Expose the opt-in pooled operator identity in the exact audit runner."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--pooled-operation-keys', action='store_true')")
needle = """            if args.profile_checks:
                e['GOOSE_NATIVE_PROFILE_BODIES'] = '1'"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
            if args.pooled_operation_keys:
                e['GOOSE_NATIVE_POOLED_OPERATION_KEYS'] = '1'""")
args.output.write_text(source)
