#!/usr/bin/env python3
"""Probe the next Blot2 body group with explicit ordered prerequisites."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('args = p.parse_args()', '''p.add_argument('--stream-call', type=int, default=1038347)
p.add_argument('--stream-callee', type=int, default=1037136)
args = p.parse_args()''')
replace("GOOSE_NATIVE_CHECKPOINT_STREAM='1038347:1037136'", "GOOSE_NATIVE_CHECKPOINT_STREAM=f'{args.stream_call}:{args.stream_callee}'")
replace("wanted = [(1, 1037136, int(regular == 'install'))]", "wanted = [(1, args.stream_callee, int(regular == 'install'))]")
args.output.write_text(source)
