#!/usr/bin/env python3
"""Compare inherited and worker-installed guard pages for sparse copies."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('args = p.parse_args()', '''p.add_argument('--replica-guard', choices=('early', 'late'))
p.add_argument('--compare-replica-guards', action='store_true')
args = p.parse_args()''')
replace("        replica = args.compare_sparse_plan", """        requested_guards = args.replica_guard
        for timing in ('early', 'late'):
            if name.endswith(f'-guard-{timing}'):
                requested_guards = timing
                name = name.removesuffix(f'-guard-{timing}')
                break
        replica = args.compare_sparse_plan""")
replace("            if replica:\n", """            if replica and requested_guards:
                e['GOOSE_NATIVE_REPLICA_GUARDS'] = requested_guards
            if replica:
""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_replica_guards:
        modes.extend(f'install-dual-guard-{timing}' for timing in ('late', 'early'))
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_replica_guards:
            for timing in ('late', 'early'):
                run(f'audit-second-dual-guard-{timing}', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
