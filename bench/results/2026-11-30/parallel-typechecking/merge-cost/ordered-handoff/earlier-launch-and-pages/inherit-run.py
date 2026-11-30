#!/usr/bin/env python3
"""Compare guarded inheritance with the exact sparse copy and ordered control."""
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
    "p.add_argument('--sparse-plan', type=Path)",
    """p.add_argument('--sparse-plan', type=Path)
p.add_argument('--inherit-plan', type=Path)
p.add_argument('--compare-inherit-plan', type=Path, action='append', default=[])""",
)
replace(
    "        replica = args.compare_sparse_plan if name.endswith('-sparse-plan') else args.sparse_plan",
    """        name, sep, index_suffix = name.partition('-inherit-')
        inherit = args.compare_inherit_plan[int(index_suffix)] if sep else args.inherit_plan
        replica = args.compare_sparse_plan if name.endswith('-sparse-plan') else args.sparse_plan""",
)
replace(
    "            if replica:\n                e['GOOSE_NATIVE_WORKER_SPARSE_PLAN'] = str(replica.resolve())",
    """            if inherit:
                e['GOOSE_NATIVE_WORKER_INHERIT_PLAN'] = str(inherit.resolve())
            elif replica:
                e['GOOSE_NATIVE_WORKER_SPARSE_PLAN'] = str(replica.resolve())""",
)
replace(
    "        if replica and regular != 'ordinary' and args.expect_sparse_reject:",
    "        if (replica or inherit) and regular != 'ordinary' and args.expect_sparse_reject:",
)
replace(
    "        did_stage = any(line.startswith(b'LIVE_SPARSE_STAGED ') for line in lines)",
    """        marker = b'LIVE_INHERIT_HOLES ' if inherit else b'LIVE_SPARSE_STAGED '
        did_stage = any(line.startswith(marker) for line in lines)""",
)
replace(
    "        replica_ok = (not replica or regular == 'ordinary' or",
    "        replica_ok = (not (replica or inherit) or regular == 'ordinary' or",
)
replace(
    "    modes = ['ordinary', 'install']",
    "    modes = ['ordinary', 'install']\n"
    "    modes.extend(f'install-inherit-{i}' for i in range(len(args.compare_inherit_plan)))",
)
replace(
    "        run('audit-second', 8, 'wasm', -1)",
    """        run('audit-second', 8, 'wasm', -1)
        for i in range(len(args.compare_inherit_plan)):
            run(f'audit-second-inherit-{i}', 8, 'wasm', -1)""",
)
args.output.write_text(source)
