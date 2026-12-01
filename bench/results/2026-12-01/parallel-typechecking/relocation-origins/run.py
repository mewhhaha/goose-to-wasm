#!/usr/bin/env python3
"""Enable a focused relocation audit in the existing comparison runner."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

point = 'cli.add_argument("--audit-wait", action="store_true")'
assert source.count(point) == 1
source = source.replace(point, point + '\ncli.add_argument("--relocation-trace", type=int)\ncli.add_argument("--alias-return-receipts", action="store_true")\ncli.add_argument("--alias-need-edges", action="store_true")\ncli.add_argument("--prefix-operator-types", action="store_true")\ncli.add_argument("--alias-effect-receipts", action="store_true")\ncli.add_argument("--reparent-build-frame", action="store_true")\ncli.add_argument("--relocation-sets", action="store_true")')
point = 'assert not args.audit_wait or args.project'
assert source.count(point) == 1
source = source.replace(point, point + '\nassert args.relocation_trace is None or args.project\nassert not (args.alias_return_receipts or args.alias_need_edges or args.prefix_operator_types or args.alias_effect_receipts or args.reparent_build_frame or args.relocation_sets) or args.project')
point = '                if args.audit_wait:'
assert source.count(point) == 1
source = source.replace(point, '''                if args.reparent_build_frame:
                    env["GOOSE_NATIVE_REPARENT_BUILD_FRAME"] = "1"
                if args.relocation_sets:
                    env["GOOSE_NATIVE_RELOCATION_SETS"] = "1"
                if args.alias_effect_receipts:
                    env["GOOSE_NATIVE_ALIAS_EFFECT_RECEIPTS"] = "1"
                if args.prefix_operator_types:
                    env["GOOSE_NATIVE_PREFIX_OPERATOR_TYPES"] = "1"
                if args.alias_need_edges:
                    env["GOOSE_NATIVE_ALIAS_NEED_EDGES"] = "1"
                if args.alias_return_receipts:
                    env["GOOSE_NATIVE_ALIAS_RETURN_RECEIPTS"] = "1"
                if args.relocation_trace is not None:
                    env["GOOSE_NATIVE_RELOCATION_TRACE"] = str(args.relocation_trace)
                    env["GOOSE_NATIVE_BUILD_FRAMES"] = "1"
''' + point)
args.output.write_text(source)
