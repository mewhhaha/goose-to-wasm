#!/usr/bin/env python3
"""Expose the opt-in direct node-extra alias trial in the runner."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = "p.add_argument('--aux-alias', action='store_true')"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--extra-alias', action='store_true')")
anchor = "            if args.aux_alias:"
assert source.count(anchor) == 1
source = source.replace(anchor, """            if args.extra_alias:
                e['GOOSE_NATIVE_DIRECT_EXTRA_ALIASES'] = '1'
""" + anchor)
args.output.write_text(source)
