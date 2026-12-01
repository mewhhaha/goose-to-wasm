#!/usr/bin/env python3
"""Enable timing of matched bodies and specializations in both workers."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--profile-overlap', action='store_true')")
needle = """            if args.profile_checks:
                e['GOOSE_NATIVE_PROFILE_BODIES'] = '1'"""
assert source.count(needle) == 1
source = source.replace(needle, needle + """
            if args.profile_overlap:
                e['GOOSE_NATIVE_PROFILE_OVERLAP'] = '1'""")
args.output.write_text(source)
