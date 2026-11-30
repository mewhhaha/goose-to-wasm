#!/usr/bin/env python3
"""Compare worker parse capacity and scheduling priority under one CPU budget."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('args = p.parse_args()', '''p.add_argument('--schedule', type=lambda v: tuple(map(int, v.split(':'))), action='append', default=[])
p.add_argument('--only-schedule', type=lambda v: tuple(map(int, v.split(':'))))
args = p.parse_args()''')
replace("        private = args.private_frontend or name.endswith('-private')", """        name, _, scheduling = name.partition('-schedule-')
        setting = tuple(map(int, scheduling.split('-'))) if scheduling else args.only_schedule
        private = args.private_frontend or bool(setting) or name.endswith('-private')""")
replace("                e['GOOSE_NATIVE_PRIVATE_FRONTEND'] = '1'", """                e['GOOSE_NATIVE_PRIVATE_FRONTEND'] = '1'
                if setting:
                    e.update(GOOSE_NATIVE_PRIVATE_JOBS=str(setting[0]), GOOSE_NATIVE_PRIVATE_NICE=str(setting[1]))""")
replace("    modes.extend(f'install@{launch}'", """    modes.extend(f'install-dual-schedule-{jobs}-{nice}' for jobs, nice in args.schedule)
    modes.extend(f'install@{launch}'""")
replace("        for jobs in (1, 4, 8):", """        for cap, nice in args.schedule:
            run(f'audit-second-dual-schedule-{cap}-{nice}', 8, 'wasm', -1)
        for jobs in (1, 4, 8):""")
args.output.write_text(s)
