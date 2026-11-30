#!/usr/bin/env python3
"""Try streaming stores when the worker saves pages before first writes."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('input', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.input.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


point = 'static uint8_t *sparse_saved;'
replace(point, point + '\nstatic bool stream_saved_pages;')
point = '    direct_saved_row = getenv("GOOSE_NATIVE_COPY_ROWS") == NULL;'
replace(point, point + '\n    stream_saved_pages = getenv("GOOSE_NATIVE_STREAM_SAVED") != NULL;')
point = 'static void sparse_fault(int signal_number'
replace(point, '''
#include <emmintrin.h>

static void sparse_save_page(uint8_t *to, const uint8_t *from, size_t bytes) {
    if (!stream_saved_pages) {
        memcpy(to, from, bytes);
        return;
    }
    /* The size and both addresses are page-aligned at the fault site. */
    for (size_t i = 0; i < bytes; i += 64) {
        const __m128i *s = (const __m128i *)(from + i);
        __m128i *d = (__m128i *)(to + i);
        _mm_stream_si128(d, _mm_load_si128(s));
        _mm_stream_si128(d + 1, _mm_load_si128(s + 1));
        _mm_stream_si128(d + 2, _mm_load_si128(s + 2));
        _mm_stream_si128(d + 3, _mm_load_si128(s + 3));
    }
    _mm_sfence();
}
''' + point)
replace('        memcpy(sparse_saved + (size_t)sparse_dirty * native_page,(void *)address,bytes);',
        '        sparse_save_page(sparse_saved + (size_t)sparse_dirty * native_page, (void *)address, bytes);')
args.output.write_text(source)
