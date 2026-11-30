#!/usr/bin/env python3
"""Compare demand-driven window priority with the fixed worker order."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    "p.add_argument('--window-gate-ms', type=int, choices=range(21))",
    """p.add_argument('--window-gate-ms', type=int, choices=range(21))
p.add_argument('--priority-windows', action='store_true')
p.add_argument('--compare-priority', action='store_true')""",
)
replace(
    "has_gate = args.window_gate_ms is not None or bool(args.compare_window_gate)",
    """has_gate = args.window_gate_ms is not None or bool(args.compare_window_gate)
assert not (args.priority_windows or args.compare_priority) or args.window_gate_ms is not None""",
)
replace(
    "        name, gate, wait = name.partition('-window-gate-')",
    """        priority = args.priority_windows or name.endswith('-priority')
        name = name.removesuffix('-priority')
        name, gate, wait = name.partition('-window-gate-')""",
)
replace(
    "                        e['GOOSE_NATIVE_WINDOW_WAIT_MS'] = str(gate_ms)",
    """                        e['GOOSE_NATIVE_WINDOW_WAIT_MS'] = str(gate_ms)
                        if priority:
                            e['GOOSE_NATIVE_PRIORITY_WINDOWS'] = '1'""",
)
replace(
    "        shadow = args.shadow_group and regular != 'ordinary'",
    """        if priority and regular != 'ordinary':
            replica_ok = replica_ok and any(line.startswith(b'LIVE_WINDOW_PRIORITY ') for line in lines)
        shadow = args.shadow_group and regular != 'ordinary'""",
)
replace(
    "    modes = ['ordinary', 'install']",
    "    modes = ['ordinary', 'install']\n"
    "    if args.compare_priority:\n"
    "        modes.append('install-priority')",
)
replace(
    "        run('audit-second', 8, 'wasm', -1)",
    "        run('audit-second', 8, 'wasm', -1)\n"
    "        if args.compare_priority:\n"
    "            run('audit-second-priority', 8, 'wasm', -1)",
)
args.output.write_text(source)
