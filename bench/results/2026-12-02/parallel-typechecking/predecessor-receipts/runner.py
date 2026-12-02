#!/usr/bin/env python3
"""Compare ready-only predecessor forwarding with the same four-worker schedule."""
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
    "p.add_argument('--compare-dispatch-cost', action='store_true')",
    """p.add_argument('--compare-dispatch-cost', action='store_true')
p.add_argument('--compare-predecessor', action='store_true')""",
)
replace(
    "        if mode == 'install-returns-pack':",
    "        if mode in ('install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
)
replace(
    """        if args.compare_prepare_reuse:
            e.pop('GOOSE_DISPATCH_EFFECT_RECEIPT', None)""",
    """        if args.compare_prepare_reuse:
            if args.compare_predecessor:
                e.pop('GOOSE_DISPATCH_PREDECESSOR_RECEIPT', None)
                e.pop('GOOSE_DISPATCH_PREDECESSOR_WAIT', None)
                if arm in ('install-predecessor', 'install-predecessor-wait'):
                    e['GOOSE_DISPATCH_PREDECESSOR_RECEIPT'] = '1'
                if arm == 'install-predecessor-wait':
                    e['GOOSE_DISPATCH_PREDECESSOR_WAIT'] = '1'
            e.pop('GOOSE_DISPATCH_EFFECT_RECEIPT', None)""",
)
replace(
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack'):",
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
)
replace(
    "            if arm in ('install-returns', 'install-returns-pack'):",
    "            if arm in ('install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
)
replace(
    """            'install-cohort', 'install-effects', 'install-returns', 'install-returns-pack')""",
    """            'install-cohort', 'install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait')""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_predecessor:
        assert args.compare_prepare_reuse and not args.compare_dispatch_cost
        modes = ['ordinary', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
