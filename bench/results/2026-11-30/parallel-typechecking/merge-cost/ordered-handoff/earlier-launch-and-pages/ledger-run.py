#!/usr/bin/env python3
"""Compare launch windows with expansion accounting enabled in worker modes."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

anchor = "p.add_argument('--aux-alias', action='store_true')"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--expansion-ledger', action='store_true')")
anchor = "            if args.aux_alias:"
assert source.count(anchor) == 1
source = source.replace(anchor, """            if args.expansion_ledger:
                e['GOOSE_NATIVE_EXPANSION_LEDGER'] = '1'
""" + anchor)
old = "GOOSE_LEASE_LOOKAHEAD=f'{launch}:{args.predecessor}',"
new = "GOOSE_LEASE_LOOKAHEAD=f'{launch}:{args.stream_call}:{args.stream_callee}',"
anchor = "        if args.serial_spans and regular == 'ordinary':"
assert source.count(anchor) == 1
before, after = source.split(anchor, 1)
assert after.count(old) == 1
source = before + anchor + after.replace(old, new)
args.output.write_text(source)
