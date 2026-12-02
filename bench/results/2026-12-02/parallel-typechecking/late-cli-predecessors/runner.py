#!/usr/bin/env python3
"""Measure the CLI handoff with the earlier prepare receipts enabled."""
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


replace("worker = dict(GOOSE_DELTA_CALLS='0',", "if args.only and os.environ.get('GOOSE_NATIVE_PREPARE_READY_ONLY'):\n"
        "    env['GOOSE_NATIVE_PREPARE_READY_ONLY'] = '1'\n"
        "worker = dict(GOOSE_DELTA_CALLS='0',")
replace("p.add_argument('--compare-late-cli-transfer', action='store_true')",
        "p.add_argument('--compare-late-cli-transfer', action='store_true')\n"
        "p.add_argument('--cli-predecessors', action='store_true')\n"
        "p.add_argument('--cli-ready-only-study', action='store_true')")
replace("        if args.member_dense:\n", "        dense_member = args.member_dense and not arm.startswith('install-cli-mirror')\n"
        "        if dense_member:\n")
replace("            use_receipt = action in ('receipt', 'initopen', 'transfer', 'early', 'core', 'commit')",
        "            if action.startswith('mirror-'):\n"
        "                action = action.removeprefix('mirror-')\n"
        "            action = action.removeprefix('ready-')\n"
        "            use_receipt = action in ('receipt', 'initopen', 'transfer', 'early', 'core', 'commit')")
replace("        if args.compare_late_cli or args.compare_late_cli_harvest or args.compare_late_cli_checkpoints:",
        "        if args.cli_predecessors and args.compare_late_cli_transfer:\n"
        "            e.pop('GOOSE_NATIVE_PREPARE_READY_ONLY', None)\n"
        "            if arm in ('install-cli-ready', 'install-cli-mirror-ready-commit'):\n"
        "                e['GOOSE_NATIVE_PREPARE_READY_ONLY'] = '1'\n"
        "            for option in ('PREDECESSOR_RECEIPT', 'EXPLAIN_RECEIPT', 'EFFECT_RECEIPT', 'RETURN_RECEIPT', 'OWNER_PREFIX'):\n"
        "                e.pop('GOOSE_DISPATCH_' + option, None)\n"
        "            for option in ('PREDECESSOR_RECEIPT', 'EXPLAIN_RECEIPT', 'EFFECT_RECEIPT', 'RETURN_RECEIPT'):\n"
        "                if arm in ('install-cli-receipts', 'install-cli-commit', 'install-cli-mirror', 'install-cli-mirror-commit', 'install-cli-mirror-ready-commit'):\n"
        "                    e['GOOSE_DISPATCH_' + option] = '1'\n"
        "            if arm.startswith('install-cli-mirror'):\n"
        "                e['GOOSE_NATIVE_SPEC_OWNER_PREFIX'] = '1'\n"
        "        if args.compare_late_cli or args.compare_late_cli_harvest or args.compare_late_cli_checkpoints:")
replace("        if prelude and regular != 'ordinary':\n            wanted = [(1, args.stream_callee, int(regular == 'install'))]",
        "        if prelude and regular != 'ordinary':\n            wanted = [(1, args.stream_callee, int(regular == 'install'))]\n"
        "        terminal_fallback = any(line.startswith(b'LIVE_TERMINAL_PREPARE_FALLBACK ') for line in lines)\n"
        "        if terminal_fallback:\n"
        "            assert e.get('GOOSE_NATIVE_PREPARE_READY_ONLY') and wanted[-1] == (2, 1028544, 1)\n"
        "            wanted.pop()")
replace("        success = (prediction_ok and replica_ok and shadow_ok and proc.returncode == 0 and output == util['EXPECTED'][kind] and",
        "        if terminal_fallback:\n"
        "            # Terminal encode and restore markers may be absent on deliberate cancellation.\n"
        "            prediction_ok = True\n"
        "            replica_ok = compile_installed and len(packets) == 3\n"
        "        success = (prediction_ok and replica_ok and shadow_ok and proc.returncode == 0 and output == util['EXPECTED'][kind] and")
replace("        modes = ['ordinary', private, f'{private}-cli-core', f'{private}-cli-commit']",
        "        assert args.cli_predecessors and private == 'install'\n"
        "        modes = ['ordinary', private, 'install-cli-receipts', 'install-cli-commit',\n"
        "                 'install-cli-mirror', 'install-cli-mirror-commit']\n"
        "        if args.cli_ready_only_study:\n"
        "            modes = ['ordinary', private, 'install-cli-ready', 'install-cli-mirror',\n"
        "                     'install-cli-mirror-commit', 'install-cli-mirror-ready-commit']")
args.output.write_text(source)
