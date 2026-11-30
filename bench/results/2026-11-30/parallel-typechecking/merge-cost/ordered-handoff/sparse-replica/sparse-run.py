#!/usr/bin/env python3
"""Compare a guarded sparse worker replica and exercise a missed-page fallback."""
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


replace('args = p.parse_args()', '''p.add_argument('--sparse-plan', type=Path)
p.add_argument('--compare-sparse-plan', type=Path)
p.add_argument('--expect-sparse-reject', action='store_true')
p.add_argument('--granule', choices=(1, 2, 4, 8, 16, 32, 64), type=int, default=4)
args = p.parse_args()''')
replace("        wide = args.wide_isolation", """        replica = args.compare_sparse_plan if name.endswith('-sparse-plan') else args.sparse_plan
        name = name.removesuffix('-sparse-plan')
        wide = args.wide_isolation""")
replace("GOOSE_NATIVE_GRANULE='4'", 'GOOSE_NATIVE_GRANULE=str(args.granule)')
replace('            if wide:\n', '''            if replica:
                e['GOOSE_NATIVE_WORKER_SPARSE_PLAN'] = str(replica.resolve())
            if wide:
''')
replace("        success = (proc.returncode", """        if replica and regular != 'ordinary' and args.expect_sparse_reject:
            wanted = []
        did_stage = any(line.startswith(b'LIVE_SPARSE_STAGED ') for line in lines)
        lost_page = any(line.startswith(b'NATIVE_WORKER_REJECTED 96 ') for line in lines)
        replica_ok = (not replica or regular == 'ordinary' or
                      (did_stage and lost_page == args.expect_sparse_reject))
        success = (replica_ok and proc.returncode""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_sparse_plan:
        modes.append('install-dual-sparse-plan')
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_sparse_plan:
            run('audit-second-dual-sparse-plan', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
