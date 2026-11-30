#!/usr/bin/env python3
"""Measure the ordinary CLI output path without writing phase statistics."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "p.add_argument('--window-gate-ms', type=int, choices=range(21))",
    """p.add_argument('--window-gate-ms', type=int, choices=range(21))
p.add_argument('--plain-output', action='store_true')""",
)
replace(
    """        cmd += ['--wasm-stats', phases, '-o', out] if kind == 'wasm' else ['--dump-ir']""",
    """        if kind == 'wasm':
            cmd += ['-o', out]
            if not args.plain_output:
                cmd += ['--wasm-stats', phases]
        else:
            cmd += ['--dump-ir']""",
)
replace(
    """    for field in ('wall_ns', 'pure_check_ns', 'lifetime_ns'):
        if paired:""",
    """    for field in ('wall_ns', 'pure_check_ns', 'lifetime_ns'):
        if paired and field in paired[0]:""",
)
replace(
    "copied=args.copied, freeze=args.freeze, expected=util['EXPECTED'],",
    "copied=args.copied, freeze=args.freeze, plain_output=args.plain_output, expected=util['EXPECTED'],",
)
args.output.write_text(source)
