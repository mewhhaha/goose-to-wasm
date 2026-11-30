#!/usr/bin/env python3
"""Compare protecting extra coordinator lookup tables across the fork."""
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


replace('args = p.parse_args()', '''p.add_argument('--wide-isolation', action='store_true')
p.add_argument('--compare-wide-isolation', action='store_true')
args = p.parse_args()''')
replace("        isolated = args.isolated_copy", """        wide = args.wide_isolation or name.endswith('-wide-isolation')
        name = name.removesuffix('-wide-isolation')
        isolated = args.isolated_copy or wide""")
replace("            if isolated:\n", """            if wide:
                e['GOOSE_NATIVE_WORKER_ISOLATE_EXTRA'] = '1'
            if isolated:
""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_wide_isolation:
        modes.append('install-dual-wide-isolation')
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_wide_isolation:
            run('audit-second-dual-wide-isolation', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
