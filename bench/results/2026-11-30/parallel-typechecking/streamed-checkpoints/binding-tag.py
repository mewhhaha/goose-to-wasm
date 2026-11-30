#!/usr/bin/env python3
"""Distinguish initialized record fields from synthetic capture bindings."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()
old = '''    if (kind == NK_FIELD &&
        (n->kind == NK_MEMBER || n->kind == NK_SELF || (n->kind == NK_BINDING && n->scope < 0)))
        return tag | TAG_NODE_SYMBOL;'''
new = '''    // A record initializer has a value. A synthetic capture binding has
    // neither a scope nor a value and its symbol is a lexical symbol ID.
    if (kind == NK_FIELD &&
        (n->kind == NK_MEMBER || n->kind == NK_SELF ||
         (n->kind == NK_BINDING && n->scope < 0 && (stream_target < 0 || n->right >= 0))))
        return tag | TAG_NODE_SYMBOL;'''
assert s.count(old) == 1
args.output.write_text(s.replace(old, new))
