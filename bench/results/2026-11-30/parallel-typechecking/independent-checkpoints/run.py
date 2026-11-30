#!/usr/bin/env python3
"""Add a two-worker arm to the streamed checkpoint benchmark."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()
s = s.replace("args = p.parse_args()", """p.add_argument('--dual', action='store_true')
p.add_argument('--compare-dual', action='store_true')
p.add_argument('--dump-dependencies', type=Path)
p.add_argument('--root-input')
p.add_argument('--root-scope')
p.add_argument('--root-audit', action='store_true')
p.add_argument('--frontier')
p.add_argument('--frontier-functions')
args = p.parse_args()""", 1)
s = s.replace("        regular = name.removesuffix('-frozen')",
              "        dual = args.dual or name.endswith('-dual')\n        regular = name.removesuffix('-dual').removesuffix('-frozen')")
s = s.replace("            if args.freeze or name.endswith('-frozen'):", """            if dual:
                e['GOOSE_NATIVE_CHECKPOINT_INDEPENDENT'] = '1'
            if args.dump_dependencies:
                e['GOOSE_NATIVE_CHECKPOINT_DUMP'] = str(args.dump_dependencies.resolve())
            if dual and args.root_input:
                e['GOOSE_NATIVE_CHECKPOINT_ROOT_INPUT'] = args.root_input
            if dual and args.root_scope:
                e['GOOSE_NATIVE_CHECKPOINT_ROOT_SCOPE'] = args.root_scope
            if dual and args.root_audit:
                e['GOOSE_NATIVE_CHECKPOINT_ROOT_AUDIT'] = '1'
            if args.frontier:
                e['GOOSE_NATIVE_CHECKPOINT_FRONTIER'] = args.frontier
            if args.frontier_functions:
                e['GOOSE_NATIVE_CHECKPOINT_FRONTIER_FUNCTION'] = args.frontier_functions
            if args.freeze or name.endswith('-frozen'):""")
s = s.replace("    modes.extend(", """    if args.compare_dual:
        modes.append('install-dual')
    modes.extend(""")
s = s.replace("        run('audit-second', 8, 'wasm', -1)",
              """        run('audit-second', 8, 'wasm', -1)
        if args.compare_dual:
            run('audit-second-dual', 8, 'wasm', -1)""")
args.output.write_text(s)
