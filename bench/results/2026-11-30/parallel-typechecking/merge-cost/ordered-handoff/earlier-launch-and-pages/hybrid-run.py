#!/usr/bin/env python3
"""Enable replacement of physically aligned, coordinator-written windows."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

anchor = "p.add_argument('--inherit-plan', type=Path)"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--hybrid-inherit', action='store_true')")
anchor = "                e['GOOSE_NATIVE_WORKER_INHERIT_PLAN'] = str(inherit.resolve())"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + """
                if args.hybrid_inherit:
                    e['GOOSE_NATIVE_WORKER_HYBRID'] = '1'""")
args.output.write_text(source)
