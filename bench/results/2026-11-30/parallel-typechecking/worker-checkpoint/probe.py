#!/usr/bin/env python3
"""Select a real nested completion point in the existing installer trial."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace("p.add_argument('--ir', action='store_true')", """p.add_argument('--ir', action='store_true')
p.add_argument('--root', type=int)
p.add_argument('--attach', choices=('audit', 'on'))
p.add_argument('--save-map', type=Path)
p.add_argument('--load-map', type=Path)
p.add_argument('--jobs', type=int, default=8)
p.add_argument('--dependencies', choices=('none', 'solve', 'group'), default='none')
p.add_argument('--report-difference', action='store_true')""")
replace("'-O0', '--jobs', '8']", "'-O0', '--jobs', str(args.jobs)]")
mark = '            if args.declarations:'
replace(mark, '''            if args.root is not None:
                e['GOOSE_NATIVE_CHECKPOINT_ROOT'] = str(args.root)
            if args.attach is not None:
                e['GOOSE_NATIVE_CHECKPOINT_ATTACH'] = args.attach
            if args.save_map:
                e['GOOSE_NATIVE_CHECKPOINT_SAVE'] = str(args.save_map.resolve())
            if args.load_map:
                e['GOOSE_NATIVE_CHECKPOINT_LOAD'] = str(args.load_map.resolve())
            if args.dependencies == 'none':
                e.pop('GOOSE_LEASE_EXCHANGE', None)
            elif args.dependencies == 'solve':
                e['GOOSE_LEASE_EXCHANGE'] = 'ready:1162775'
            if args.report_difference:
                e['GOOSE_NATIVE_STATE_DIAGNOSTICS'] = '1'
''' + mark)
replace("b'NATIVE_PACKET ', b'NATIVE_WORKER_'", "b'NATIVE_PACKET', b'NATIVE_WORKER_', b'LOOK_SERIAL ', b'LOOK_EARLY '")
replace("                                  ir=args.ir, rows=rows)",
        "                                  ir=args.ir, root=args.root, jobs=args.jobs, dependencies=args.dependencies, attach=args.attach,\n                                  loaded_map=args.load_map is not None, rows=rows)")
args.output.write_text(s)
