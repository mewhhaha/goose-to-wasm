#!/usr/bin/env python3
"""Compare seam and full page recovery after all four installs."""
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
    "p.add_argument('--compare-join-ahead', action='store_true')",
    """p.add_argument('--compare-join-ahead', action='store_true')
p.add_argument('--compare-recovery', action='store_true')""",
)
replace(
    """                 'install-explain-both': 'both'}.get(mode)""",
    """                 'install-explain-both': 'both',
                 'install-explain-prefix-full': 'prefix'}.get(mode)""",
)
replace(
    "        restore = args.restore_prepare_pages\n",
    """        restore = 'full' if arm == 'install-explain-prefix-full' else args.restore_prepare_pages
""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_recovery:
        assert args.compare_join_ahead
        modes = ['ordinary', 'install-explain-prefix', 'install-explain-prefix-full']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
