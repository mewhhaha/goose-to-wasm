#!/usr/bin/env python3
"""Select structural instance identities in ordered build probes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()
needle = 'args = p.parse_args()'
assert source.count(needle) == 1
source = source.replace(needle, "p.add_argument('--structural-keys', action='store_true')\np.add_argument('--instance-aliases', action='store_true')\n" + needle)
needle = '            if args.function_alias:\n'
assert source.count(needle) == 1
source = source.replace(needle, "            if args.structural_keys:\n                e['GOOSE_NATIVE_STRUCTURAL_INSTANCE_KEYS'] = '1'\n            if args.instance_aliases:\n                e['GOOSE_NATIVE_INSTANCE_ALIASES'] = '1'\n" + needle)
args.output.write_text(source)
