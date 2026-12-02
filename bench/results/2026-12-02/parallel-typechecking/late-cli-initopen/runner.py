#!/usr/bin/env python3
"""Add a matched initOpen-catalog arm to the four-packet timing runner."""
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f"Expected one anchor, found {source.count(old)}: {old}")
    source = source.replace(old, new, 1)


replace(
    "p.add_argument('--compare-late-cli-receipt', action='store_true')",
    """p.add_argument('--compare-late-cli-receipt', action='store_true')
p.add_argument('--compare-late-cli-initopen', action='store_true')""",
)
replace(
    "                 'install-explain-prefix-private-huge-cli-receipt': 'prefix',",
    """                 'install-explain-prefix-private-huge-cli-receipt': 'prefix',
                 'install-explain-prefix-private-huge-cli-initopen': 'prefix',""",
)
replace(
    """        if args.compare_late_cli_receipt:
            action = arm.rsplit('-cli-', 1)[-1] if '-cli-' in arm else 'trace'
            e['GOOSE_FIRST_CLI_SLICE'] = 'prepare' if action == 'receipt' else action
            for name in ('RECEIPT', 'DECLARED_ROOTS', 'OWNER_ROOTS'):
                e.pop('GOOSE_FIRST_CLI_' + name, None)
                if action == 'receipt':
                    e['GOOSE_FIRST_CLI_' + name] = '1'""",
    """        if args.compare_late_cli_receipt or args.compare_late_cli_initopen:
            action = arm.rsplit('-cli-', 1)[-1] if '-cli-' in arm else 'trace'
            use_receipt = action in ('receipt', 'initopen')
            e['GOOSE_FIRST_CLI_SLICE'] = 'prepare' if use_receipt else action
            for name in ('RECEIPT', 'DECLARED_ROOTS', 'OWNER_ROOTS', 'INITOPEN_RECEIPT'):
                e.pop('GOOSE_FIRST_CLI_' + name, None)
            if use_receipt:
                for name in ('RECEIPT', 'DECLARED_ROOTS', 'OWNER_ROOTS'):
                    e['GOOSE_FIRST_CLI_' + name] = '1'
            if action == 'initopen':
                e['GOOSE_FIRST_CLI_INITOPEN_RECEIPT'] = 'all'""",
)
replace(
    """        modes = [private, f'{private}-cli-prepare', f'{private}-cli-receipt']""",
    """        modes = [private, f'{private}-cli-prepare', f'{private}-cli-receipt']
    if args.compare_late_cli_initopen:
        assert args.member_dense and args.compare_node_image == 'huge'
        private = 'install-explain-prefix-private-huge'
        modes = [private, f'{private}-cli-receipt', f'{private}-cli-initopen']""",
)

Path(sys.argv[2]).write_text(source)
