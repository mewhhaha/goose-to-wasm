#!/usr/bin/env python3
"""Enable resumed call-edge projection in the direct compiler benchmark."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = 'cli.add_argument("--relocation-sets", action="store_true")'
assert source.count(point) == 1
source = source.replace(point, point + '\ncli.add_argument("--direct-edge-journal", action="store_true")\ncli.add_argument("--direct-list-audit", action="store_true")\ncli.add_argument("--root-index-audit", action="store_true")\ncli.add_argument("--root-action-journal", action="store_true")')
point = 'assert not args.audit_wait or args.project'
assert source.count(point) == 1
source = source.replace(point, point + '\nassert not (args.direct_edge_journal or args.direct_list_audit or args.root_index_audit or args.root_action_journal) or args.project')
point = '                if args.reparent_build_frame:'
assert source.count(point) == 1
source = source.replace(point, '''                if args.root_action_journal:
                    env["GOOSE_NATIVE_ROOT_ACTION_JOURNAL"] = "1"
                if args.root_index_audit:
                    env["GOOSE_NATIVE_ROOT_INDEX_AUDIT"] = "1"
                if args.direct_list_audit:
                    env["GOOSE_NATIVE_DIRECT_LIST_AUDIT"] = "1"
                if args.direct_edge_journal:
                    env["GOOSE_NATIVE_DIRECT_EDGE_JOURNAL"] = "1"
''' + point)
args.output.write_text(source)
