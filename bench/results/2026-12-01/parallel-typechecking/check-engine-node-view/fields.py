#!/usr/bin/env python3
"""Translate escaped Node field loads and stores while preserving GRef identity."""
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
node_fields = re.search(r'typedef struct \{([^{}]*)\} g_t17;', text)
assert node_fields is not None
field_types = set(re.findall(r'\bg_t(\d+) f\d+;', node_fields[1]))
assert field_types == {'4', '5'}


def restore_store(match):
    if match['type'] in field_types or match['type'] == '17':
        return match[0]
    pointer = 'g_ptr' if match['nonnull'] else 'g_address'
    return match['start'] + pointer + '(p)'


stores = r'(?P<start>void g_store_(?P<nonnull>nn_)?(?P<type>\d+)\(GRef p,\w+ v\)\{memcpy\()g_checked_write\(p\)'
text, count = re.subn(stores, restore_store, text)
assert count > 100


def resolve_load(match):
    if match['type'] not in field_types:
        return match[0]
    null_guard = '' if match['nonnull'] else 'if (__builtin_expect(!p,0)) g_panic("null reference"); '
    return match['start'] + null_guard + match['memcpy'] + 'g_checked_read(p)'


loads = r'(?P<start>g_t\d+ g_load_(?P<nonnull>nn_)?(?P<type>\d+)\(GRef p\) \{)(?P<memcpy>g_t\d+ v; memcpy\(&v,)g_(?:ptr|address)\(p\)'
text, count = re.subn(loads, resolve_load, text)
assert count > 100
assert len(re.findall(r'g_t[45] g_load_(?:nn_)?[45]\(GRef p\) \{[^}]*g_checked_read\(p\)', text)) == 4
target.write_text(text)
