#!/usr/bin/env python3
"""Validate capture-span matching against the ordered prepare check."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--capture-owner-spans', action='store_true')")
needle = """            if args.extra_alias:
                e['GOOSE_NATIVE_DIRECT_EXTRA_ALIASES'] = '1'"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
            if args.capture_owner_spans:
                assert args.extra_alias and args.only == 'audit-second'
                e['GOOSE_NATIVE_CAPTURE_OWNER_SPANS'] = '1'""")
args.output.write_text(source)
