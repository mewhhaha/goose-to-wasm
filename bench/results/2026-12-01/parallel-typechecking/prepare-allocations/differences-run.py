#!/usr/bin/env python3
"""Continue the diagnostic audit through checker table comparisons."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = "p.add_argument('--profile-checks', action='store_true')"
assert source.count(needle) == 1
source = source.replace(needle, needle + "\np.add_argument('--prepare-differences', action='store_true')")
needle = "                e['GOOSE_NATIVE_PREPARE_ORIGINS'] = '1'"
assert source.count(needle) == 1
source = source.replace(needle, needle + """
                if args.prepare_differences:
                    e['GOOSE_NATIVE_PREPARE_DIFFERENCES'] = '1'""")
args.output.write_text(source)
