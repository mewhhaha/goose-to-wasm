#!/usr/bin/env python3
"""Select direct-worker audits and actual publication in the frozen benchmark."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert_before(point, text):
    global source
    assert source.count(point) == 1, point
    source = source.replace(point, text + point)


insert_before('cli.add_argument("--root-action-journal", action="store_true")', """\
cli.add_argument("--inventory", action="store_true")
cli.add_argument("--prefix", action="store_true")
cli.add_argument("--install", action="store_true")
cli.add_argument("--compare-install", action="store_true")
cli.add_argument("--compare-sparse", action="store_true")
cli.add_argument("--sparse", action="store_true")
cli.add_argument("--segments", action="store_true")
cli.add_argument("--compare-segments", action="store_true")
""")
insert_before('                if args.root_action_journal:', """\
                if args.inventory:
                    env["GOOSE_NATIVE_DIRECT_INVENTORY"] = "1"
                if args.segments or mode == "direct-segments":
                    env["GOOSE_NATIVE_DIRECT_SEGMENTS"] = "1"
                if args.sparse or args.segments or mode in ("direct-sparse", "direct-segments"):
                    env["GOOSE_NATIVE_DIRECT_SPARSE"] = "1"
                if args.install or mode in ("direct-install", "direct-sparse", "direct-segments"):
                    env["GOOSE_NATIVE_DIRECT_INSTALL"] = "1"
                if args.prefix:
                    env["GOOSE_NATIVE_DIRECT_PREFIX"] = "1"
""")
insert_before('if args.cuts:\n', """\
if args.compare_sparse or args.compare_segments:
    modes = [(mode, call) for mode, call in modes if mode != "direct"]
if args.compare_install or args.compare_sparse:
    modes.extend(("direct-install", call) for call in args.launch)
if args.compare_sparse or args.compare_segments:
    modes.extend(("direct-sparse", call) for call in args.launch)
if args.compare_segments:
    modes.extend(("direct-segments", call) for call in args.launch)
""")
insert_before('assert not args.audit_wait or args.project', """\
assert not (args.sparse or args.segments) or args.install
assert not (args.install or args.compare_install or args.compare_sparse or args.compare_segments) or (args.prefix and args.project)
""")
insert_before('            elif mode == "cuts":', """\
                if args.install or mode in ("direct-install", "direct-sparse", "direct-segments"):
                    ok = ok and has("LIVE_DIRECT_INSTALLED")
                if args.segments or mode == "direct-segments":
                    ok = ok and has("LIVE_DIRECT_SEGMENTS")
""")
args.output.write_text(source)
