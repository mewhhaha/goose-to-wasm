#!/usr/bin/env python3
"""Activate allocation traces in the prepare diagnostic audit."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-origins', action='store_true')")
needle = """            if args.profile_checks:
                e['GOOSE_NATIVE_PROFILE_BODIES'] = '1'"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
            if args.prepare_origins:
                assert args.only == 'audit-second' and args.stream_callee == 1028544
                e['GOOSE_NATIVE_PREPARE_ORIGINS'] = '1'""")
args.output.write_text(source)
