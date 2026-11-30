#!/usr/bin/env python3
"""Compare child-only page copies made before the fork."""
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


replace('args = p.parse_args()', '''p.add_argument('--isolated-copy', action='store_true')
p.add_argument('--compare-isolated-copy', action='store_true')
args = p.parse_args()''')
replace("        order = args.copy_order", """        isolated = args.isolated_copy or name.endswith('-isolated-copy')
        name = name.removesuffix('-isolated-copy')
        order = args.copy_order""")
replace("            if order:\n", """            if isolated:
                e['GOOSE_NATIVE_WORKER_ISOLATE'] = '1'
            if order:
""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_isolated_copy:
        modes.append('install-dual-isolated-copy')
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_isolated_copy:
            run('audit-second-dual-isolated-copy', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
