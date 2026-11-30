#!/usr/bin/env python3
"""Compare bounded first-write gates and ungated worker snapshots."""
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
    "p.add_argument('--compare-hybrid-worker', action='store_true')",
    """p.add_argument('--compare-hybrid-worker', action='store_true')
p.add_argument('--window-gate-ms', type=int, choices=range(21))
p.add_argument('--compare-window-gate', type=int, choices=range(21), action='append', default=[])""",
)
replace(
    """assert not (args.hybrid_worker or args.compare_hybrid_worker) or (args.hybrid_inherit and args.inherit_plan)""",
    """has_gate = args.window_gate_ms is not None or bool(args.compare_window_gate)
assert not (args.hybrid_worker or args.compare_hybrid_worker or has_gate) or (args.hybrid_inherit and args.inherit_plan)""",
)
replace(
    "        child_copy = args.hybrid_worker or name.endswith('-worker-windows')",
    """        name, gate, wait = name.partition('-window-gate-')
        gate_ms = int(wait) if gate else args.window_gate_ms
        child_copy = gate_ms is not None or args.hybrid_worker or name.endswith('-worker-windows')""",
)
replace(
    "                        e['GOOSE_NATIVE_HYBRID_IN_WORKER'] = '1'",
    """                        e['GOOSE_NATIVE_HYBRID_IN_WORKER'] = '1'
                    if gate_ms is not None:
                        e['GOOSE_NATIVE_WINDOW_WAIT_MS'] = str(gate_ms)""",
)
replace(
    "        shadow = args.shadow_group and regular != 'ordinary'",
    """        if gate_ms is not None and regular != 'ordinary':
            replica_ok = replica_ok and any(line.startswith(b'LIVE_WINDOW_GATE_START ') for line in lines)
        shadow = args.shadow_group and regular != 'ordinary'""",
)
replace(
    "        modes.append('install-worker-windows')",
    """        modes.append('install-worker-windows')
    modes.extend(f'install-window-gate-{wait}' for wait in args.compare_window_gate)""",
)
replace(
    "            run('audit-second-worker-windows', 8, 'wasm', -1)",
    """            run('audit-second-worker-windows', 8, 'wasm', -1)
        for wait in args.compare_window_gate:
            run(f'audit-second-window-gate-{wait}', 8, 'wasm', -1)""",
)
args.output.write_text(source)
