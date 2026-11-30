#!/usr/bin/env python3
"""Compare a worker mapping handoff before the coordinator's first write."""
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


replace('args = p.parse_args()', '''p.add_argument('--copy-order', action='store_true')
p.add_argument('--compare-copy-order', action='store_true')
args = p.parse_args()''')
replace("        prepare = args.packet_prepare", """        order = args.copy_order or name.endswith('-copy-order')
        name = name.removesuffix('-copy-order')
        prepare = args.packet_prepare""")
replace('''            if args.worker_copy:
                e['GOOSE_NATIVE_WORKER_COPY'] = '1'
''', '''            if args.worker_copy:
                e['GOOSE_NATIVE_WORKER_COPY'] = '1'
            if order:
                e['GOOSE_NATIVE_WORKER_COPY_ORDER'] = '1'
''')
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_copy_order:
        modes.append('install-dual-copy-order')
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_copy_order:
            run('audit-second-dual-copy-order', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
