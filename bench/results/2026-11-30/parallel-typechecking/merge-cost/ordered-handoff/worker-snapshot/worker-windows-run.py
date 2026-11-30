#!/usr/bin/env python3
"""Compare coordinator and worker snapshot creation on the same inherited ranges."""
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
    "p.add_argument('--hybrid-inherit', action='store_true')",
    """p.add_argument('--hybrid-inherit', action='store_true')
p.add_argument('--hybrid-worker', action='store_true')
p.add_argument('--compare-hybrid-worker', action='store_true')""",
)
replace(
    "args = p.parse_args()",
    """args = p.parse_args()
assert not (args.hybrid_worker or args.compare_hybrid_worker) or (args.hybrid_inherit and args.inherit_plan)""",
)
replace(
    "        name, _, other_launch = mode.partition('@')",
    """        name, _, other_launch = mode.partition('@')
        child_copy = args.hybrid_worker or name.endswith('-worker-windows')
        name = name.removesuffix('-worker-windows')""",
)
replace(
    "                    e['GOOSE_NATIVE_WORKER_HYBRID'] = '1'",
    """                    e['GOOSE_NATIVE_WORKER_HYBRID'] = '1'
                    if child_copy:
                        e['GOOSE_NATIVE_HYBRID_IN_WORKER'] = '1'""",
)
replace(
    "        replica_ok = (not (replica or inherit) or regular == 'ordinary' or\n"
    "                      (did_stage and lost_page == args.expect_sparse_reject))",
    """        replica_ok = (not (replica or inherit) or regular == 'ordinary' or
                      (did_stage and lost_page == args.expect_sparse_reject))
        if child_copy and regular != 'ordinary' and not args.expect_sparse_reject:
            replica_ok = replica_ok and any(line.startswith(b'LIVE_HYBRID_WORKER_COPY ') for line in lines)""",
)
replace(
    "    modes = ['ordinary', 'install']",
    "    modes = ['ordinary', 'install']\n"
    "    if args.compare_hybrid_worker:\n"
    "        modes.append('install-worker-windows')",
)
replace(
    "        run('audit-second', 8, 'wasm', -1)",
    "        run('audit-second', 8, 'wasm', -1)\n"
    "        if args.compare_hybrid_worker:\n"
    "            run('audit-second-worker-windows', 8, 'wasm', -1)",
)
args.output.write_text(source)
