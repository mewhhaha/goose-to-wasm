#!/usr/bin/env python3
"""Keep node-valued and symbol-valued references in their own ID domains."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()
old = '''static int32_t live_symbol(int32_t id, bool node) {
    id = (int32_t)live_node_id(O_NODES, id);
    return node ? id : (int32_t)live_node_id(O_SYMBOLS, id);
}'''
new = '''static int32_t live_symbol(int32_t id, bool node) {
    if (stream_target >= 0) return (int32_t)live_node_id(node ? O_NODES : O_SYMBOLS, id);
    id = (int32_t)live_node_id(O_NODES, id);
    return node ? id : (int32_t)live_node_id(O_SYMBOLS, id);
}'''
assert s.count(old) == 1
args.output.write_text(s.replace(old, new))
