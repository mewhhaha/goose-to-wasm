#!/usr/bin/env python3
"""Compare background packet-page preparation with the ordered join."""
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


replace('args = p.parse_args()', '''p.add_argument('--packet-prepare', action='store_true')
p.add_argument('--compare-packet-prepare', action='store_true')
args = p.parse_args()''')
replace("        child_pages = args.worker_pages or name.endswith('-pages-worker')", """        prepare = args.packet_prepare or name.endswith('-prepared')
        name = name.removesuffix('-prepared')
        child_pages = args.worker_pages or name.endswith('-pages-worker')""")
replace("            if child_pages or args.worker_copy:", """            if prepare:
                e['GOOSE_NATIVE_PACKET_PREPARE'] = '1'
            if child_pages or args.worker_copy:""")
replace('    modes.extend(f\'install-dual-schedule-', '''    if args.compare_packet_prepare:
        modes.append('install-dual-prepared')
    modes.extend(f'install-dual-schedule-''')
replace('        for cap, nice in args.schedule:', '''        if args.compare_packet_prepare:
            run('audit-second-dual-prepared', 8, 'wasm', -1)
        for cap, nice in args.schedule:''')
args.output.write_text(source)
