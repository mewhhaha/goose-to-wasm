#!/usr/bin/env python3
"""Compare continuations after the two later worker packets."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


replace(
    "p.add_argument('--compare-late-cli-harvest', action='store_true')",
    """p.add_argument('--compare-late-cli-harvest', action='store_true')
p.add_argument('--compare-late-cli-checkpoints', choices=('complete', 'prepare', 'both'))
p.add_argument('--compare-late-cli-receipt', action='store_true')
p.add_argument('--late-cli-dense-workers', action='store_true')""",
)
replace(
    "                 'install-explain-prefix-private-huge-cli-defer': 'prefix',",
    """                 'install-explain-prefix-private-huge-cli-defer': 'prefix',
                 'install-explain-prefix-private-huge-cli-complete': 'prefix',
                 'install-explain-prefix-private-huge-cli-prepare': 'prefix',
                 'install-explain-prefix-private-huge-cli-receipt': 'prefix',""",
)
replace(
    "        if args.compare_late_cli or args.compare_late_cli_harvest:",
    """        if args.compare_late_cli_receipt:
            action = arm.rsplit('-cli-', 1)[-1] if '-cli-' in arm else 'trace'
            e['GOOSE_FIRST_CLI_SLICE'] = 'prepare' if action == 'receipt' else action
            for name in ('RECEIPT', 'DECLARED_ROOTS', 'OWNER_ROOTS'):
                e.pop('GOOSE_FIRST_CLI_' + name, None)
                if action == 'receipt':
                    e['GOOSE_FIRST_CLI_' + name] = '1'
        if args.compare_late_cli or args.compare_late_cli_harvest or args.compare_late_cli_checkpoints:""",
)
replace(
    "        plan = args.stream_plan",
    """        if args.late_cli_dense_workers:
            snapshot_variant = None
        plan = args.stream_plan""",
)
replace(
    "        if preparation and configured_mode != 'ordinary':\n            assert args.dual and args.payload_first_root",
    """        if args.late_cli_dense_workers:
            preparation = None
        if preparation and configured_mode != 'ordinary':
            assert args.dual and args.payload_first_root""",
)
replace(
    "    for index in range(args.rounds if args.only is None else 0):",
    """    if args.compare_late_cli_checkpoints:
        assert args.member_dense and args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        choices = ('complete', 'prepare') if args.compare_late_cli_checkpoints == 'both' else (
            args.compare_late_cli_checkpoints,)
        modes = [private, *(f'{private}-cli-{mode}' for mode in choices)]
    if args.compare_late_cli_receipt:
        assert args.member_dense and args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        modes = [private, f'{private}-cli-prepare', f'{private}-cli-receipt']
    for index in range(args.rounds if args.only is None else 0):""",
)
args.output.write_text(source)
