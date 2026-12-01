#!/usr/bin/env python3
"""Add phase and guard tests for the pinned read-only checkout."""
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


replace("'backed-sparse-checkout', 'trial-backed-sparse-checkout')", "'backed-sparse-checkout', 'trial-backed-sparse-checkout',\n"
        "                             'readonly-sparse-checkout', 'trial-readonly-sparse-checkout', 'write-readonly-sparse-checkout',\n"
        "                             'pool-readonly-sparse-checkout', 'huge-readonly-sparse-checkout', 'tuned-readonly-sparse-checkout', 'trial-tuned-readonly-sparse-checkout', 'arena-control')")
replace("if 'fast' in variant or 'backed' in variant:", "if any(name in variant for name in ('fast', 'backed', 'readonly')):")
replace("        if 'backed' in variant:\n            assert args.arena_plan", "        if 'backed' in variant or 'readonly' in variant:\n            assert args.arena_plan")
replace("        if 'sparse' in variant:", "        if 'readonly' in variant:\n"
        "            env['GOOSE_COMPILE_READONLY_ARENAS'] = '1'\n"
        "        if variant.startswith('write-readonly'):\n"
        "            env['GOOSE_COMPILE_READONLY_WRITE_TEST'] = '1'\n"
        "        if variant.removeprefix('trial-').startswith(('pool-readonly', 'tuned-readonly')):\n"
        "            env['GOOSE_COMPILE_PRIVATE_KEEP_POOL'] = '1'\n"
        "        if variant.removeprefix('trial-').startswith(('huge-readonly', 'tuned-readonly')):\n"
        "            env['GOOSE_COMPILE_PRIVATE_HUGEPAGE'] = '1'\n"
        "        if 'sparse' in variant:")
replace("    if variant == 'ordinary':\n        if args.profile:", "    if variant == 'arena-control':\n"
        "        assert args.arena_plan\n"
        "        return switches('ordinary') | dict(\n"
        "            GOOSE_COMPILE_READONLY_ARENAS='1',\n"
        "            GOOSE_NATIVE_LIVE_ARENAS=str(args.arena_plan.resolve()))\n"
        "    if variant == 'ordinary':\n        if args.profile:")
replace("if variant == 'ordinary' else", "if variant in ('ordinary', 'arena-control') else")
replace("variant not in ('ordinary', 'unpatched')", "variant not in ('ordinary', 'unpatched', 'arena-control')")
replace("    exact = result.returncode", "    if 'readonly' in variant:\n"
        "        mode_ok &= any(line.startswith(b'LIVE_ARENA_READONLY ') for line in lines)\n"
        "        if variant.removeprefix('trial-').startswith(('pool-readonly', 'huge-readonly', 'tuned-readonly')):\n"
        "            runtime = [line.split()[1:] for line in lines if line.startswith(b'LIVE_CHECKOUT_COPY_RUNTIME ')]\n"
        "            expected = [b'1' if jobs > 1 and not variant.startswith('huge-') else b'0',\n"
        "                        b'0' if variant.startswith('pool-') else b'1']\n"
        "            mode_ok &= runtime == ([expected] if b'1' in expected else [])\n"
        "        if variant.startswith('write-readonly'):\n"
        "            mode_ok &= any(line.startswith(b'LIVE_ARENA_DETACH ') and int(line.split()[1]) >= 1\n"
        "                           for line in lines)\n"
        "    exact = result.returncode")
args.output.write_text(source)
