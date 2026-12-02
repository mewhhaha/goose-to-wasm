#!/usr/bin/env python3
"""Measure publication against the same CLI continuation with no node packet."""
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


replace("p.add_argument('--compare-late-cli-initopen', action='store_true')",
        "p.add_argument('--compare-late-cli-initopen', action='store_true')\n"
        "p.add_argument('--compare-late-cli-transfer', action='store_true')\n"
        "p.add_argument('--transfer-audit', action='store_true')\n"
        "p.add_argument('--stable-transfer-layout', action='store_true')")
replace(
    "        arm = mode",
    "        arm = mode\n"
    "        fixed = args.stable_transfer_layout and mode.startswith('install-cli-')\n"
    "        if fixed: mode = 'install'",
)
replace("        option_arm = 'install-explain' if ahead else arm",
        "        option_arm = 'install-explain' if ahead else 'install' if fixed else arm")
replace("                 'install-explain-prefix-private-huge-cli-initopen': 'prefix',",
        "                 'install-explain-prefix-private-huge-cli-initopen': 'prefix',\n"
        "                 'install-explain-prefix-private-huge-cli-transfer': 'prefix',")
replace("if args.compare_late_cli_receipt or args.compare_late_cli_initopen:",
        "if args.compare_late_cli_receipt or args.compare_late_cli_initopen or args.compare_late_cli_transfer:")
replace("use_receipt = action in ('receipt', 'initopen')",
        "use_receipt = action in ('receipt', 'initopen', 'transfer')")
replace("'OWNER_ROOTS', 'INITOPEN_RECEIPT')", "'OWNER_ROOTS', 'INITOPEN_RECEIPT', 'TRANSFER')")
replace("            if action == 'initopen':\n                e['GOOSE_FIRST_CLI_INITOPEN_RECEIPT'] = 'all'",
        "            if action in ('initopen', 'transfer'):\n                e['GOOSE_FIRST_CLI_INITOPEN_RECEIPT'] = 'all'\n"
        "            if action == 'transfer':\n                e['GOOSE_FIRST_CLI_TRANSFER'] = 'audit' if args.transfer_audit else 'pack'")
replace("    for index in range(args.rounds if args.only is None else 0):",
        "    if args.compare_late_cli_transfer:\n"
        "        assert args.member_dense\n"
        "        if args.stable_transfer_layout:\n"
        "            assert args.stream_snapshot == 'file' and not args.compare_join_ahead\n"
        "            private = 'install'\n"
        "        else:\n"
        "            assert args.compare_node_image == 'huge'\n"
        "            private = 'install-explain-prefix-private-huge'\n"
        "        modes = [private, f'{private}-cli-initopen', f'{private}-cli-transfer']\n"
        "    for index in range(args.rounds if args.only is None else 0):")
args.output.write_text(source)
