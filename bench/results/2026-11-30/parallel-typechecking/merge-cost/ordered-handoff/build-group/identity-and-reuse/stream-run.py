#!/usr/bin/env python3
"""Check configurable consecutive checkpoint IDs against the ordered output."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
anchor = "p.add_argument('--stream-callee', type=int, default=1037136)"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\np.add_argument('--first-expected', type=int, default=1028193)")
old = """        wanted = {'ordinary': [], 'trial': [(0, 1028193, 0), (1, 1037136, 0)],
                  'install': [(0, 1028193, 1), (1, 1037136, 1)],
                  'audit-second': [(0, 1028193, 1), (1, 1037136, 0)]}[regular]"""
new = """        first, second = args.first_expected, args.stream_callee
        wanted = {'ordinary': [], 'trial': [(0, first, 0), (1, second, 0)],
                  'install': [(0, first, 1), (1, second, 1)],
                  'audit-second': [(0, first, 1), (1, second, 0)]}[regular]"""
assert source.count(old) == 1
args.output.write_text(source.replace(old, new))
