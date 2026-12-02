#!/usr/bin/env python3
"""Alternate the CLI fork and post-encoding continuation in one binary."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace("'OWNER_ROOTS', 'INITOPEN_RECEIPT', 'TRANSFER')",
        "'OWNER_ROOTS', 'INITOPEN_RECEIPT', 'TRANSFER', 'EARLY_FORK')")
replace("use_receipt = action in ('receipt', 'initopen', 'transfer')",
        "use_receipt = action in ('receipt', 'initopen', 'transfer', 'early')")
replace("if action in ('initopen', 'transfer'):", "if action in ('initopen', 'transfer', 'early'):")
replace("if action == 'transfer':\n",
        "if action == 'early':\n"
        "                e['GOOSE_FIRST_CLI_EARLY_FORK'] = '1'\n"
        "            if action in ('transfer', 'early'):\n")
replace("modes = [private, f'{private}-cli-initopen', f'{private}-cli-transfer']",
        "assert args.stable_transfer_layout\n"
        "        modes = [private, f'{private}-cli-transfer', f'{private}-cli-early']")
args.output.write_text(source)
