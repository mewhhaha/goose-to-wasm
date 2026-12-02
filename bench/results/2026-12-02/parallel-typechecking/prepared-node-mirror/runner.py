#!/usr/bin/env python3
"""Compare preparation modes for the four-worker node mirror."""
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
    "p.add_argument('--pair-image', choices=('fallocate', 'touch'))",
    """p.add_argument('--pair-image', choices=('fallocate', 'touch', 'retain', 'huge'))
p.add_argument('--compare-node-image', choices=('all', 'touch', 'retain', 'huge'))""",
)
replace(
    """                 'install-explain-prefix-private-full': 'prefix'}.get(mode)""",
    """                 'install-explain-prefix-private-full': 'prefix',
                 'install-explain-prefix-private-touch': 'prefix',
                 'install-explain-prefix-private-retain': 'prefix',
                 'install-explain-prefix-private-huge': 'prefix'}.get(mode)""",
)
replace(
    "        preparation = args.pair_image",
    """        preparations = {
            'install-explain-prefix-private-touch': 'touch',
            'install-explain-prefix-private-retain': 'retain',
            'install-explain-prefix-private-huge': 'huge',
        }
        preparation = preparations.get(arm, args.pair_image)""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_node_image:
        assert args.compare_private_pages and not args.compare_private_recovery
        private = 'install-explain-prefix-private'
        modes = ['ordinary', private]
        choices = ('touch', 'retain', 'huge') if args.compare_node_image == 'all' else (args.compare_node_image,)
        modes.extend(f'{private}-{choice}' for choice in choices)
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
