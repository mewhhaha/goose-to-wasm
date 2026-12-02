#!/usr/bin/env python3
"""Compare preparing immutable matches and retaining the owner index prefix."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


replace(
    "p.add_argument('--compare-explain', action='store_true')",
    """p.add_argument('--compare-explain', action='store_true')
p.add_argument('--compare-join-ahead', action='store_true')""",
)
replace(
    """        arm = mode
        if mode in ('install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):""",
    """        arm = mode
        ahead = {'install-explain-plan': 'plan', 'install-explain-prefix': 'prefix',
                 'install-explain-both': 'both'}.get(mode)
        if ahead:
            mode = 'install-explain'
        if mode in ('install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):""",
)
replace(
    """        e = env.copy()
        if args.compare_prepare_reuse:""",
    """        option_arm = 'install-explain' if ahead else arm
        e = env.copy()
        if args.compare_join_ahead:
            e.pop('GOOSE_DISPATCH_EARLY_CHOICES', None)
            e.pop('GOOSE_DISPATCH_OWNER_PREFIX', None)
            if ahead in ('plan', 'both'):
                e['GOOSE_DISPATCH_EARLY_CHOICES'] = '1'
            if ahead in ('prefix', 'both'):
                e['GOOSE_DISPATCH_OWNER_PREFIX'] = '1'
        if e.get('GOOSE_DISPATCH_OWNER_PREFIX') and mode != 'ordinary':
            e['GOOSE_NATIVE_SPEC_OWNER_PREFIX'] = '1'
        if args.compare_prepare_reuse:""",
)
replace(
    "                if arm in ('install-predecessor', 'install-predecessor-wait', 'install-explain'):",
    "                if option_arm in ('install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    "                if arm == 'install-explain':",
    "                if option_arm == 'install-explain':",
)
replace(
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
    "            if option_arm in ('install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    "            if arm in ('install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
    "            if option_arm in ('install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    "        use_cohort = not args.compare_prepare_reuse or arm in (",
    "        use_cohort = not args.compare_prepare_reuse or option_arm in (",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_join_ahead:
        assert args.compare_explain
        modes = ['ordinary', 'install-explain', 'install-explain-plan',
                 'install-explain-prefix', 'install-explain-both']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
