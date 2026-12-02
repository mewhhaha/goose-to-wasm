#!/usr/bin/env python3
"""Compare terminal page recovery on the same fast receipt schedule."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def substitute(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


substitute("p.add_argument('--cli-ready-only-study', action='store_true')",
           "p.add_argument('--cli-ready-only-study', action='store_true')\n"
           "p.add_argument('--compare-terminal-maintenance', action='store_true')\n"
           "p.add_argument('--terminal-maintenance-candidates', nargs='+',\n"
           "               choices=('no-seam', 'one-lane', 'three-lanes', 'choices', 'combined'),\n"
           "               default=('no-seam', 'one-lane', 'three-lanes', 'combined'))")
substitute("if args.phase_stats:\n    args.plain_output = False",
           "if args.compare_terminal_maintenance:\n"
           "    assert args.stable_transfer_layout and args.cli_predecessors and args.compare_late_cli_transfer\n"
           "    assert args.restore_prepare_pages == 'seam' and not args.cli_ready_only_study\n"
           "    assert not args.data_pages\n"
           "if args.phase_stats:\n    args.plain_output = False")
substitute("                if arm in ('install-cli-receipts', 'install-cli-commit', 'install-cli-mirror', 'install-cli-mirror-commit', 'install-cli-mirror-ready-commit'):",
           "                if arm in ('install-cli-receipts', 'install-cli-commit') or arm.startswith('install-cli-mirror'):")
substitute("        predicted = args.predict_prepare_prefix or name.endswith('-predicted')",
           "        if args.compare_terminal_maintenance and arm.endswith('-no-seam'):\n"
           "            restore = None\n"
           "        predicted = args.predict_prepare_prefix or name.endswith('-predicted')")
substitute("        if args.compare_late_cli or args.compare_late_cli_harvest or args.compare_late_cli_checkpoints:",
           "        if args.compare_terminal_maintenance:\n"
           "            e.pop('GOOSE_DISPATCH_EARLY_CHOICES', None)\n"
           "            if arm.endswith(('-one-lane', '-combined')):\n"
           "                e['GOOSE_NATIVE_PREPARE_SEAM_WORKERS'] = '1'\n"
           "            elif arm.endswith('-three-lanes'):\n"
           "                e['GOOSE_NATIVE_PREPARE_SEAM_WORKERS'] = '3'\n"
           "            if arm.endswith(('-choices', '-combined')):\n"
           "                e['GOOSE_DISPATCH_EARLY_CHOICES'] = '1'\n"
           "        if args.compare_late_cli or args.compare_late_cli_harvest or args.compare_late_cli_checkpoints:")
substitute("        if terminal_fallback:\n            # Terminal encode and restore markers may be absent on deliberate cancellation.",
           "        if args.compare_terminal_maintenance:\n"
           "            overlaps = [line.split()[1] for line in lines if line.startswith(b'LIVE_PREP_SEAM_OVERLAP ')]\n"
           "            lanes = e.get('GOOSE_NATIVE_PREPARE_SEAM_WORKERS')\n"
           "            expected_overlap = [lanes.encode()] if lanes and jobs >= 4 else []\n"
           "            replica_ok &= overlaps == expected_overlap\n"
           "        if terminal_fallback:\n            # Terminal encode and restore markers may be absent on deliberate cancellation.")
substitute("    for index in range(args.rounds if args.only is None else 0):",
           "    if args.compare_terminal_maintenance:\n"
           "        mirror = 'install-cli-mirror'\n"
           "        modes = ['ordinary', mirror]\n"
           "        modes.extend(f'{mirror}-{mode}' for mode in args.terminal_maintenance_candidates)\n"
           "        if args.reference_compiler:\n"
           "            modes.insert(1, 'ordinary-reference')\n"
           "    for index in range(args.rounds if args.only is None else 0):")
args.output.write_text(source)
