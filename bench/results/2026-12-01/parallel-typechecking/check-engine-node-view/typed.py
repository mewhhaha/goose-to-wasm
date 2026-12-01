#!/usr/bin/env python3
"""Limit checked-view reads to the generated Node accessors and installer."""
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('static GS_INLINE unsigned char *g_ptr(GRef ref) {\n',
        'static GS_INLINE unsigned char *g_checked_read(GRef ref) {\n')
replace('''static GS_INLINE unsigned char *g_address(GRef ref) {
    if (__builtin_expect(!ref, 0)) g_panic("null reference");
    return g_ptr(ref);
}''', '''static GS_INLINE unsigned char *g_ptr(GRef ref) { return (unsigned char *)(uintptr_t)ref; }
static GS_INLINE unsigned char *g_address(GRef ref) { if(__builtin_expect(!ref,0))g_panic("null reference");return (unsigned char *)(uintptr_t)ref; }''')
text, count = re.subn(r'\(\(const g_t17\*\)g_(?:ptr|address)\(', '((const g_t17*)g_checked_read(', text)
assert count > 9000
text, count = re.subn(r'(g_t17 g_load_(?:nn_)?17\(GRef p\) \{g_t17 v; memcpy\(&v,)g_(?:ptr|address)\(p\)', r'\1g_checked_read(p)', text)
assert count == 2
replace('''        if (memcmp(g_ptr(source), expected, span)) return 1;''',
        '''        if (memcmp(g_checked_read(source), expected, span)) return 1;''')
replace('''    return g_ptr(g_ref(r.data + (size_t)i * (size_t)width));''',
        '''    return g_checked_read(g_ref(r.data + (size_t)i * (size_t)width));''')
replace('''    memcpy(&result, g_ptr(g_ref(array.data + (size_t)target * sizeof result)), sizeof result);''',
        '''    memcpy(&result, g_checked_read(g_ref(array.data + (size_t)target * sizeof result)), sizeof result);''')
target.write_text(text)
