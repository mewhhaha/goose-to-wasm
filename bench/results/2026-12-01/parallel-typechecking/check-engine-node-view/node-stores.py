#!/usr/bin/env python3
"""Keep the generic scalar store path untouched in the typed prototype."""
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def restore(match):
    if int(match['type']) == 17:
        return match[0]
    pointer = 'g_ptr' if match['nonnull'] else 'g_address'
    return match['start'] + pointer + '(p)'


pattern = r'(?P<start>void g_store_(?P<nonnull>nn_)?(?P<type>\d+)\(GRef p,\w+ v\)\{memcpy\()g_checked_write\(p\)'
text, count = re.subn(pattern, restore, text)
assert count > 100
assert len(re.findall(r'void g_store_(?:nn_)?17\(GRef p,\w+ v\)\{memcpy\(g_checked_write', text)) == 2
target.write_text(text)
