#!/usr/bin/env python3
"""Compare the two ready-only predecessor receipts and ordered checking."""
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
    "p.add_argument('--compare-predecessor', action='store_true')",
    """p.add_argument('--compare-predecessor', action='store_true')
p.add_argument('--compare-explain', action='store_true')""",
)
replace(
    "        if mode in ('install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
    "        if mode in ('install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    """                if arm in ('install-predecessor', 'install-predecessor-wait'):
                    e['GOOSE_DISPATCH_PREDECESSOR_RECEIPT'] = '1'""",
    """                if arm in ('install-predecessor', 'install-predecessor-wait', 'install-explain'):
                    e['GOOSE_DISPATCH_PREDECESSOR_RECEIPT'] = '1'
                e.pop('GOOSE_DISPATCH_EXPLAIN_RECEIPT', None)
                if arm == 'install-explain':
                    e['GOOSE_DISPATCH_EXPLAIN_RECEIPT'] = '1'""",
)
replace(
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
    "            if arm in ('install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    "            if arm in ('install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait'):",
    "            if arm in ('install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain'):",
)
replace(
    "            'install-cohort', 'install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait')",
    "            'install-cohort', 'install-effects', 'install-returns', 'install-returns-pack', 'install-predecessor', 'install-predecessor-wait', 'install-explain')",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_explain:
        assert args.compare_predecessor
        modes = ['ordinary', 'install-predecessor', 'install-explain']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
