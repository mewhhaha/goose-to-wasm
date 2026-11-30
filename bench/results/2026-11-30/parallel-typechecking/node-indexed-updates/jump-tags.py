#!/usr/bin/env python3
"""Relocate break and continue targets as node IDs in the native packet."""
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


replace('    NK_ARM = 32,', '    NK_ARM = 32,\n    NK_BREAK = 34,\n    NK_CONTINUE = 35,')
replace('static uint8_t live_node_tags(const LiveNode *n) {\n    uint8_t tag = 0;',
        '''static uint8_t live_node_tags(const LiveNode *n) {
    /* check_jump stores the enclosing target node in this field. */
    if (n->kind == NK_BREAK || n->kind == NK_CONTINUE)
        return TAG_NODE_SYMBOL;
    uint8_t tag = 0;''')
args.output.write_text(source)
