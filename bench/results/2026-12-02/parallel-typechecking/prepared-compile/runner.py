#!/usr/bin/env python3
"""Compare prepared images with the existing standalone compile checkout."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace("'fast-sparse-checkout', 'trial-fast-sparse-checkout'),",
        "'fast-sparse-checkout', 'trial-fast-sparse-checkout',\n"
        "                             'prime-file-fast-sparse-checkout', 'prime-views-fast-sparse-checkout',\n"
        "                             'trial-prime-file-fast-sparse-checkout', 'trial-prime-views-fast-sparse-checkout',\n"
        "                             'project-fast-sparse-checkout', 'project-prime-views-fast-sparse-checkout',\n"
        "                             'trial-project-prime-views-fast-sparse-checkout'),")
replace("parser.add_argument('--private-plan', type=Path)",
        "parser.add_argument('--private-plan', type=Path)\n"
        "parser.add_argument('--prime-plan')\nparser.add_argument('--projected-layout')\nparser.add_argument('--projection-plan')\n"
        "parser.add_argument('--layout', action='store_true')\nparser.add_argument('--prime-at-entry', action='store_true')\nparser.add_argument('--access', action='store_true')")
replace('def switches(variant):', 'def switches(variant, jobs, kind):')
replace('environment | switches(variant)', 'environment | switches(variant, jobs, kind)')
replace("    if variant.startswith('hold'):\n        env['GOOSE_COMPILE_HOLD_SNAPSHOT'] = '1'", """    if args.profile and variant.endswith('checkout'):
        env['GOOSE_COMPILE_PRIVATE_TIMING'] = '1'
    if 'project-' in variant:
        assert args.projection_plan
        plan = args.projection_plan.format(jobs=jobs, kind=kind)
        env['GOOSE_COMPILE_PRIVATE_PROJECT'] = str(Path(plan).resolve())
    if args.access and variant.endswith('checkout'):
        env['GOOSE_COMPILE_PRIVATE_ACCESS'] = '1'
    if args.layout:
        env['GOOSE_COMPILE_PRIVATE_LAYOUT'] = '1'
    if 'prime-' in variant:
        layout = args.projected_layout if 'project-' in variant else args.prime_plan
        assert layout
        plan = layout.format(jobs=jobs, kind=kind)
        env['GOOSE_COMPILE_PRIVATE_PRIME'] = str(Path(plan).resolve())
        if args.prime_at_entry:
            env['GOOSE_COMPILE_PRIVATE_PRIME_AT_ENTRY'] = '1'
        if 'prime-views' in variant:
            env['GOOSE_COMPILE_PRIVATE_PRIME_VIEWS'] = '1'
    if variant.startswith('hold'):
        env['GOOSE_COMPILE_HOLD_SNAPSHOT'] = '1'""")
replace("    exact = result.returncode", """    prepared = next((list(map(int, line.split()[1:])) for line in lines
                     if line.startswith(b'LIVE_CHECKOUT_PRIME_USED ')), [])
    if 'prime-' in variant:
        mode_ok &= bool(prepared and prepared[0] and
                        ('prime-views' not in variant or prepared[1] > 0))
    exact = result.returncode""")
replace('ledger=ledger, compared=compared)', 'ledger=ledger, compared=compared, prepared=prepared)')
target.write_text(text)
