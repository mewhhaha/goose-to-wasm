#!/usr/bin/env python3
"""Compare ordinary checking, four checkpoints, staging, and CLI adoption."""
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


replace("('receipt', 'initopen', 'transfer', 'early')", "('receipt', 'initopen', 'transfer', 'early', 'core', 'commit')")
replace("'TRANSFER', 'EARLY_FORK')", "'TRANSFER', 'EARLY_FORK', 'CORE', 'INSTALL', 'TRANSFER_WAIT')")
replace("('initopen', 'transfer', 'early')", "('initopen', 'transfer', 'early', 'core', 'commit')")
replace("if action == 'early':", "if action in ('early', 'core', 'commit'):")
replace("if action in ('transfer', 'early'):",
        "if action in ('core', 'commit'):\n"
        "                e['GOOSE_FIRST_CLI_CORE'] = '1'\n"
        "                e['GOOSE_FIRST_CLI_INSTALL'] = 'stage' if action == 'core' else 'commit'\n"
        "            if action in ('transfer', 'early', 'core', 'commit'):")
replace("modes = [private, f'{private}-cli-transfer', f'{private}-cli-early']",
        "modes = ['ordinary', private, f'{private}-cli-core', f'{private}-cli-commit']")
args.output.write_text(source)
