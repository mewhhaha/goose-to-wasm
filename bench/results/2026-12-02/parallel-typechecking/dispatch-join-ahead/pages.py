#!/usr/bin/env python3
"""Compare page recovery and isolate the first worker's node mappings."""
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
p.add_argument('--compare-recovery', action='store_true')
p.add_argument('--isolate-compile-pages', action='store_true')
p.add_argument('--compare-private-pages', action='store_true')
p.add_argument('--compare-private-recovery', action='store_true')""",
)
replace(
    """                 'install-explain-both': 'both'}.get(mode)""",
    """                 'install-explain-both': 'both',
                 'install-explain-prefix-full': 'prefix',
                 'install-explain-prefix-private': 'prefix',
                 'install-explain-prefix-private-full': 'prefix'}.get(mode)""",
)
replace(
    "        snapshot_variant = file_mode or args.stream_snapshot",
    """        snapshot_variant = ('file' if arm.startswith('install-explain-prefix-private')
                            else file_mode or args.stream_snapshot)""",
)
replace(
    "        restore = args.restore_prepare_pages\n",
    """        restore = 'full' if arm.endswith(('-prefix-full', '-private-full')) else args.restore_prepare_pages
""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_recovery:
        assert args.compare_join_ahead
        modes = ['ordinary', 'install-explain-prefix', 'install-explain-prefix-full']
    if args.isolate_compile_pages:
        assert args.data_pages and args.serial_spans
        modes = ['ordinary', 'install-compile', 'install']
    if args.compare_private_pages:
        assert args.compare_join_ahead and args.stream_plan and not args.stream_snapshot
        modes = ['ordinary', 'install-explain-prefix', 'install-explain-prefix-private']
        if args.compare_private_recovery:
            modes = ['ordinary', 'install-explain-prefix-private', 'install-explain-prefix-private-full']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
