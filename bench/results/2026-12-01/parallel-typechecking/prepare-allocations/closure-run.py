#!/usr/bin/env python3
"""Select the worker function whose closure should be compared."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-function', type=int)")
needle = "                e['GOOSE_NATIVE_PREPARE_ORIGINS'] = '1'"
assert source.count(needle) == 1
source = source.replace(needle, needle + """
                if args.prepare_function is not None:
                    e['GOOSE_NATIVE_PREPARE_FUNCTION'] = str(args.prepare_function)""")
args.output.write_text(source)
