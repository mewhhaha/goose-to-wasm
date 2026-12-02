#!/usr/bin/env python3
"""Compare the ordered, existing receipt, and expanded receipt arms."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("runner", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.runner.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    """        if mode == 'install-cohort':
            mode = 'install'""",
    """        if mode in ('install-cohort', 'install-effects', 'install-returns'):
            mode = 'install'""",
)
replace(
    """        e = env.copy()
        if span:""",
    """        e = env.copy()
        if args.compare_prepare_reuse:
            e.pop('GOOSE_DISPATCH_EFFECT_RECEIPT', None)
            e.pop('GOOSE_DISPATCH_RETURN_RECEIPT', None)
            if arm in ('install-effects', 'install-returns'):
                e['GOOSE_DISPATCH_EFFECT_RECEIPT'] = '1'
            if arm == 'install-returns':
                e['GOOSE_DISPATCH_RETURN_RECEIPT'] = '1'
        if span:""",
)
replace(
    """        tokens = args.sibling_peers if not args.compare_prepare_reuse or arm == 'install-cohort' else None""",
    """        use_cohort = not args.compare_prepare_reuse or arm in (
            'install-cohort', 'install-effects', 'install-returns')
        tokens = args.sibling_peers if use_cohort else None""",
)
replace(
    """                        and (not args.compare_prepare_reuse or arm == 'install-cohort')):""",
    """                        and use_cohort):""",
)
replace(
    """        modes = ['ordinary', 'install', 'install-receipt-both', 'install-cohort']""",
    """        modes = ['ordinary', 'install-cohort', 'install-effects', 'install-returns']""",
)
args.output.write_text(source)
