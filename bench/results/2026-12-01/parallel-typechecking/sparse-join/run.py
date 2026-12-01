#!/usr/bin/env python3
"""Select the sparse join in the same-binary Blot2 comparison."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def before(point, fragment):
    global source
    assert source.count(point) == 1, point
    source = source.replace(point, fragment + point)


before('cli.add_argument("--rounds"', """\
cli.add_argument("--patchwise", action="store_true")
cli.add_argument("--compare-patches", action="store_true")
""")
before("if args.cuts:\n", """\
if args.compare_patches:
    assert args.prefix and args.project and args.launch
    modes = [(mode, call) for mode, call in modes if mode == "ordinary"]
    modes.extend((mode, call) for call in args.launch
                 for mode in ("direct-parallel", "direct-patchwise"))
""")
before('                extra_roots = ', """\
                if args.patchwise or mode == "direct-patchwise":
                    env["GOOSE_NATIVE_DIRECT_PATCHWISE"] = "1"
                if mode == "direct-patchwise":
                    env.update(GOOSE_NATIVE_DIRECT_INSTALL="1", GOOSE_NATIVE_DIRECT_SEGMENTS="1",
                               GOOSE_NATIVE_DIRECT_SPARSE="1", GOOSE_NATIVE_DIRECT_COMPACT="1",
                               GOOSE_NATIVE_DIRECT_PARALLEL_STAGE="1")
""")
before('            result["success"] = ok', """\
            if mode == "direct-patchwise":
                ok = ok and has("LIVE_DIRECT_INSTALLED") and has("LIVE_DIRECT_OMITTED_INDEXES")
""")
args.output.write_text(source)
