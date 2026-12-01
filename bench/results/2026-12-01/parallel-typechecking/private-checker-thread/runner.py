#!/usr/bin/env python3
"""Add the thread checkout and trial to the existing early-checker benchmark."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one runner anchor: {old[:120]}')
    source = source.replace(old, new)


replace("'hold', 'hold-mirror', 'mirror-backed')",
        "'hold', 'hold-mirror', 'mirror-backed', 'checkout', 'trial-checkout',\n"
        "                             'sparse-checkout', 'trial-sparse-checkout', 'fast-sparse-checkout', 'trial-fast-sparse-checkout')")
replace("parser.add_argument('--arena-plan', type=Path)",
        "parser.add_argument('--arena-plan', type=Path)\n"
        "parser.add_argument('--private-plan', type=Path)")
replace("    if variant.startswith('hold'):\n        env['GOOSE_COMPILE_HOLD_SNAPSHOT'] = '1'", """    if variant.endswith('checkout'):
        env.update(GOOSE_COMPILE_PRIVATE_CHECKER='1', GOOSE_NATIVE_LAUNCH_MIRROR_PAGES='1',
                   GOOSE_NATIVE_COMPLETE_PACK_VECTOR='1',
                   GOOSE_NATIVE_BODY_INDEX_TAILS='1', GOOSE_NATIVE_BODY_INDEX_BOUNDS='1',
                   GOOSE_NATIVE_BODY_PUBLICATION='1')
        if 'fast' in variant:
            env.update(GOOSE_NATIVE_SHARED_APPEND='wide', GOOSE_COMPILE_PRIVATE_RECLAIM='1')
        if 'sparse' in variant:
            assert args.private_plan
            env['GOOSE_COMPILE_PRIVATE_PLAN'] = str(args.private_plan.resolve())
    if variant.startswith('hold'):
        env['GOOSE_COMPILE_HOLD_SNAPSHOT'] = '1'""")
replace("    exact = result.returncode", """    if variant.endswith('checkout'):
        mode_ok &= any(line.startswith(b'LIVE_CHECKOUT_START ') for line in lines)
        mode_ok &= b'LIVE_CHECKOUT_JOIN 0\\n' in lines
    exact = result.returncode""")
args.output.write_text(source)
