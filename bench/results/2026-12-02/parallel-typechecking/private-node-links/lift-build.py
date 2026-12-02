#!/usr/bin/env python3
"""Include link-only functions in the worker's cloned checker call graph."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
value = source.read_text()
old = "slots = {1: ('g_t5', 8, 'flags'), 10: ('g_t4', 48, 'type'),"
new = """slots = {1: ('g_t5', 8, 'flags'), 4: ('g_t4', 24, 'first'),
         5: ('g_t4', 28, 'last'), 6: ('g_t4', 32, 'next'), 10: ('g_t4', 48, 'type'),"""
assert value.count(old) == 1
value = value.replace(old, new)
assert value.count('(1[012]|1)') == 1
value = value.replace('(1[012]|1)', '(1[012]|[1456])')
target.write_text(value)
