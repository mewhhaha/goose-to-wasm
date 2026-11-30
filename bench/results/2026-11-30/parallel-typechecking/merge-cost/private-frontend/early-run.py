#!/usr/bin/env python3
"""Add the private frontend arm to the coordinator comparison."""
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


replace('args = p.parse_args()', '''p.add_argument('--private-frontend', action='store_true')
p.add_argument('--compare-private-frontend', action='store_true')
args = p.parse_args()''')
replace("        async_collapse = args.async_collapse or name.endswith('-async')", """        private = args.private_frontend or name.endswith('-private')
        name = name.removesuffix('-private')
        async_collapse = args.async_collapse or name.endswith('-async')""")
replace("            if args.profile_parts:", """            if private:
                e['GOOSE_NATIVE_PRIVATE_FRONTEND'] = '1'
            if args.profile_parts:""")
replace("\n    if args.compare_async_collapse:\n", """
    if args.compare_private_frontend:
        modes.append('install-dual-private')
    if args.compare_async_collapse:
""")
replace("        if args.compare_async_collapse:\n            run(", """        if args.compare_private_frontend:
            run('audit-second-dual-private', 8, 'wasm', -1)
        if args.compare_async_collapse:
            run(""")
args.output.write_text(s)
