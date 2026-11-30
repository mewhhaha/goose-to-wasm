#!/usr/bin/env python3
"""Extend the existing larger-closure runner with declaration aliasing."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


mark = "p.add_argument('--anchors', action='store_true')"
replace(mark, mark + "\np.add_argument('--declarations', action='store_true')\np.add_argument('--scopes', action='store_true')\np.add_argument('--rewrites', action='store_true')\np.add_argument('--details', action='store_true')\np.add_argument('--shared', choices=('nodes', 'wide'))\np.add_argument('--only')")
mark = "        for pair, group in data['candidates'].items():"
replace(mark, mark + "\n            if args.only and args.only != pair:\n                continue")
mark = "            if args.anchors:\n"
replace(mark, "            if args.declarations:\n                e['GOOSE_NATIVE_DECLARATION_ALIASES'] = '1'\n"
              "            if args.scopes:\n                e['GOOSE_NATIVE_SCOPE_ALIASES'] = '1'\n"
              "            if args.rewrites:\n                e['GOOSE_NATIVE_REWRITE_ALIASES'] = '1'\n"
              "            if args.details:\n                e['GOOSE_NATIVE_PACKET_DETAIL'] = '1'\n"
              "            if args.shared:\n                e['GOOSE_NATIVE_SHARED_APPEND'] = args.shared\n" + mark)
args.output.write_text(source)
