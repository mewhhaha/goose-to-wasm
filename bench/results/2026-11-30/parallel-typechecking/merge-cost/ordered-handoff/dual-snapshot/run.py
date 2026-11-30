#!/usr/bin/env python3
"""Compare the two-checkpoint baseline with a shared worker launch image."""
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
    "p.add_argument('--dual', action='store_true')",
    """p.add_argument('--dual', action='store_true')
p.add_argument('--dual-snapshot-plan', type=Path)
p.add_argument('--dual-hybrid-plan', type=Path)
p.add_argument('--compare-dual-snapshots', action='store_true')""",
)
replace(
    "args = p.parse_args()",
    """args = p.parse_args()
if args.dual_snapshot_plan or args.dual_hybrid_plan:
    assert args.dual and not args.expansion_ledger
    assert not args.worker_access and not args.private_frontend and not args.ordered_prelude
assert not args.compare_dual_snapshots or (args.dual_snapshot_plan and args.dual_hybrid_plan)""",
)
replace(
    "        name, _, other_launch = mode.partition('@')",
    """        name, _, other_launch = mode.partition('@')
        snapshot = None
        snapshot_hybrid = name.endswith('-dual-hybrid')
        if snapshot_hybrid:
            snapshot = args.dual_hybrid_plan
            name = name.removesuffix('-dual-hybrid')
        elif name.endswith('-dual-snapshot'):
            snapshot = args.dual_snapshot_plan
            name = name.removesuffix('-dual-snapshot')
        elif not args.compare_dual_snapshots:
            snapshot_hybrid = args.dual_hybrid_plan is not None
            snapshot = args.dual_hybrid_plan or args.dual_snapshot_plan""",
)
replace(
    "            if dual:\n                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'",
    """            if dual:
                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'
            if snapshot:
                assert dual and not prelude
                e['GOOSE_NATIVE_DUAL_SNAPSHOT_PLAN'] = str(snapshot.resolve())
                if snapshot_hybrid:
                    e['GOOSE_NATIVE_WORKER_HYBRID'] = '1'""",
)
replace(
    "        if (replica or inherit) and regular != 'ordinary' and args.expect_sparse_reject:",
    "        if (replica or inherit or snapshot) and regular != 'ordinary' and args.expect_sparse_reject:",
)
replace(
    "        shadow = args.shadow_group and regular != 'ordinary'",
    """        if snapshot and regular != 'ordinary':
            replica_ok = (replica_ok and lost_page == args.expect_sparse_reject and
                          any(line.startswith(b'LIVE_DUAL_SNAPSHOT ') for line in lines))
        shadow = args.shadow_group and regular != 'ordinary'""",
)
replace(
    "    modes = ['ordinary', 'install']",
    """    modes = ['ordinary', 'install']
    if args.compare_dual_snapshots:
        modes.extend(('install-dual-snapshot', 'install-dual-hybrid'))""",
)
replace(
    "        run('audit-second', 8, 'wasm', -1)",
    """        run('audit-second', 8, 'wasm', -1)
        if args.compare_dual_snapshots:
            run('audit-second-dual-snapshot', 8, 'wasm', -1)
            run('audit-second-dual-hybrid', 8, 'wasm', -1)""",
)
args.output.write_text(source)
