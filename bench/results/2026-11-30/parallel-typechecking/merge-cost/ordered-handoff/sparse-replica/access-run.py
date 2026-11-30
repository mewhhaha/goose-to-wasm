#!/usr/bin/env python3
"""Enable the worker's diagnostic read and write inventory."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()

needle = 'args = p.parse_args()'
assert source.count(needle) == 1
source = source.replace(needle, "p.add_argument('--worker-access', action='store_true')\n" + needle)
needle = '            if args.write_inventory:\n'
assert source.count(needle) == 1
source = source.replace(needle, "            if args.worker_access:\n                e['GOOSE_NATIVE_WORKER_ACCESS_PROBE'] = '1'\n" + needle)
args.output.write_text(source)
