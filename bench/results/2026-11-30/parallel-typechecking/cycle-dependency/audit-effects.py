#!/usr/bin/env python3
"""Read effect roots behind large rejected dependency packets."""
import argparse
import json
from pathlib import Path
import struct
import sys

cli = argparse.ArgumentParser(description=__doc__)
for name in ('image_loader', 'captures', 'layout', 'output'):
    cli.add_argument(name, type=Path)
args = cli.parse_args()
sys.path.insert(0, str(args.image_loader.resolve()))
from images import load_images

base, serial = load_images(args.captures, args.layout, ('fork', 'ordered-out'))
functions = (812117, 226773, 662868, 110362, 189882)
symbol_limit = len(base['Program.symbols'])


def spelling(token):
    if token < 0:
        return ''
    start, end = struct.unpack_from('<ii', serial['Program.tokens'][token], 8)
    return bytes(serial['Program.text'][start:end]).decode(errors='replace')


def declaration(node):
    if node < 0:
        return ''
    return spelling(struct.unpack_from('<i', serial['Program.nodes'][node], 20)[0])


rows = []
for fn in functions:
    self_effect, _, count = struct.unpack_from('<qqi', serial['Checker.effect_lists'][fn])
    outside = []
    while self_effect >= 0:
        _, root, kind, self_effect = struct.unpack_from('<4q', serial['Checker.effects'][self_effect])
        token, ty, node, scope, slot, flags, _, owner, *_ = struct.unpack_from('<14q', serial['Program.symbols'][root])
        if (flags & 2 and root < symbol_limit) or (owner == fn and flags & 4):
            continue
        owner_flags = struct.unpack_from('<q', serial['Program.nodes'][owner], 8)[0] if owner >= 0 else 0
        outside.append(dict(root=root, name=spelling(token), kind=kind, flags=flags, type=ty,
                            node=node, scope=scope, slot=slot, owner=owner,
                            owner_name=declaration(owner), owner_flags=owner_flags, pre_split=root < symbol_limit))
    rows.append(dict(function=fn, name=declaration(fn), effects=count, excluded=outside))
args.output.write_text(json.dumps(dict(symbol_limit=symbol_limit, rows=rows), indent=2) + '\n')
