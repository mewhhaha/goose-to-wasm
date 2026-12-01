#!/usr/bin/env python3
"""Compare a backed checker checkout with the same compiler's ordinary path."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one runner anchor: {old[:120]}')
    source = source.replace(old, new)


replace("'fast-sparse-checkout', 'trial-fast-sparse-checkout')", "'fast-sparse-checkout', 'trial-fast-sparse-checkout',\n"
        "                             'backed-sparse-checkout', 'trial-backed-sparse-checkout')")
replace("if 'fast' in variant:", "if 'fast' in variant or 'backed' in variant:")
replace("        if 'sparse' in variant:", "        if 'backed' in variant:\n"
        "            assert args.arena_plan\n"
        "            env['GOOSE_NATIVE_LIVE_ARENAS'] = str(args.arena_plan.resolve())\n"
        "        if 'sparse' in variant:")
replace("        mode_ok &= b'LIVE_CHECKOUT_JOIN 0\\n' in lines", "        mode_ok &= b'LIVE_CHECKOUT_JOIN 0\\n' in lines\n"
        "        if 'backed' in variant:\n"
        "            mode_ok &= any(line.startswith(b'LIVE_CHECKOUT_BORROWED ') and\n"
        "                           int(line.split()[1]) > 0 for line in lines)")
args.output.write_text(source)
