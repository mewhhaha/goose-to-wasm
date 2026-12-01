#!/usr/bin/env python3
"""Locate the generic references that still read a checked node."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
old = '''static GS_INLINE unsigned char *g_ptr(GRef ref) { return (unsigned char *)(uintptr_t)ref; }
static GS_INLINE unsigned char *g_address(GRef ref) { if(__builtin_expect(!ref,0))g_panic("null reference");return (unsigned char *)(uintptr_t)ref; }'''
assert text.count(old) == 1
text = text.replace(old, r'''static uint8_t g_node_generic_sites[1800000];
static GS_NOINLINE unsigned char *g_node_generic_slow(GRef ref, unsigned line) {
    unsigned char *original = (void *)(uintptr_t)ref;
    unsigned char *checked = g_checked_read(ref);
    if (original != checked && line < sizeof g_node_generic_sites && !g_node_generic_sites[line]) {
        const uintptr_t offset = (uintptr_t)ref - g_checked_origin;
        size_t length = 64 - (offset & 63);
        if (memcmp(original, checked, length)) {
            g_node_generic_sites[line] = 1;
            fprintf(stderr, "LIVE_ENGINE_LANE_CHECKED_GENERIC %u %zu %zu\n",
                    line, (size_t)(offset/64), (size_t)(offset%64));
        }
    }
    return checked;
}
static GS_INLINE unsigned char *g_node_generic(GRef ref, unsigned line) {
    if (__builtin_expect((uintptr_t)ref - g_checked_origin < g_checked_bytes, 0))
        return g_node_generic_slow(ref, line);
    return (unsigned char *)(uintptr_t)ref;
}
static GS_INLINE unsigned char *g_node_address(GRef ref, unsigned line) {
    if (__builtin_expect(!ref, 0)) g_panic("null reference");
    return g_node_generic(ref, line);
}
#define g_ptr(ref) g_node_generic((ref), __LINE__)
#define g_address(ref) g_node_address((ref), __LINE__)''')
target.write_text(text)
