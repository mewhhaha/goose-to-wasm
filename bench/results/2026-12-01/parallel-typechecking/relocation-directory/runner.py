#!/usr/bin/env python3
"""Add checked comparisons of the node relocation directory to the Blot2 runner."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f'expected one runner anchor: {old[:120]}')
    source = source.replace(old, new)


replace("p.add_argument('--scratch-arena-plan', type=Path)", """p.add_argument('--scratch-arena-plan', type=Path)
p.add_argument('--directory-variants', nargs='+', choices=('worker', 'coordinator'), default=[])
p.add_argument('--node-directory', choices=('worker', 'coordinator'))""")
replace("        name, _, scope_variant = name.partition('-scopes-')", """        name, _, directory = name.partition('-directory-')
        directory = directory or (args.node_directory if name != 'ordinary' else None)
        if directory:
            e['GOOSE_JOIN_NODE_DIRECTORY'] = directory
        else:
            e.pop('GOOSE_JOIN_NODE_DIRECTORY', None)
        name, _, scope_variant = name.partition('-scopes-')""")
replace("        shadow = args.shadow_group and regular != 'ordinary'", """        if directory:
            directories = [line.split()[1:3] for line in lines if line.startswith(b'LIVE_NODE_DIRECTORY ')]
            replica_ok = replica_ok and directories == [[stage, directory.encode()] for stage in (b'0', b'1', b'1')]
        shadow = args.shadow_group and regular != 'ordinary'""")
replace("    for index in range(args.rounds if args.only is None else 0):", """    if args.directory_variants:
        assert args.compare_sibling_bodies
        modes = ['ordinary', 'install-replay-scratch-keyed-scopes-stable']
        modes.extend(f'install-replay-scratch-keyed-scopes-stable-directory-{where}'
                     for where in args.directory_variants)
    for index in range(args.rounds if args.only is None else 0):""")
args.output.write_text(source)
