#!/usr/bin/env python3
"""Use the same node image setup in the idle-fork control."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
old = '''static void engine_idle_worker(void) {
    SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);'''
assert text.count(old) == 1
text = text.replace(old, '''static void engine_idle_worker(void) {
    engine_side = 1;
    engine_node_child();
    SPARSE_REQUIRE(close(engine_idle_pipes[1]) == 0);''')
target.write_text(text)
