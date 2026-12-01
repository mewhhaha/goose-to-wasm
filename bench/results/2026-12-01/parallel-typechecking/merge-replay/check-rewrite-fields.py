#!/usr/bin/env python3
"""Verify the selective reader against the packet format for every mask."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--cc', default='clang')
    args = parser.parse_args()
    source = args.source.read_text()
    layout = source.index('enum {\n    LF_INTEGER,')
    functions = source.index('static size_t rewrite_field_offset(')
    snippet = source[layout:source.index('\n};', layout) + 3]
    snippet += '\n' + source[functions:source.index('static void live_rewrite_aliases_selective(', functions)]
    harness = r"""
int main(void) {
    for (unsigned raw = 0; raw <= UINT16_MAX; ++raw) {
        uint8_t bytes[128] = {0};
        const uint16_t mask = raw;
        const uint32_t node = 885105;
        memcpy(bytes, &node, 4);
        memcpy(bytes + 4, &mask, 2);
        unsigned size = 6;
        for (unsigned f = 0; f < LF_COUNT; ++f) {
            assert(rewrite_field_offset(mask & ((1U << LF_COUNT) - 1), f) == size - 6);
            if (!(raw & (1U << f))) continue;
            memset(bytes + size, f + 1, f < 2 ? 16 : 8);
            size += f < 2 ? 16 : 8;
            if (f == LF_AUX) bytes[size++] = 1;
        }
        const uint8_t *cursor = bytes;
        unsigned fields;
        uint32_t observed_node;
        const uint8_t *payload = scan_rewrite_fields(&cursor, bytes + size, &fields, &observed_node);
        assert(cursor == bytes + size && observed_node == node && payload == bytes + 6);
        assert(fields == (raw & ((1U << LF_COUNT) - 1)));
        for (unsigned f = 0; f < LF_COUNT; ++f)
            if (fields & (1U << f)) assert(payload[rewrite_field_offset(fields, f)] == f + 1);
    }
    puts("65536 node packet masks and field offsets matched");
}
"""
    with TemporaryDirectory(prefix='goose-check-rewrite-fields-') as name:
        work = Path(name)
        program = work / 'fields.c'
        program.write_text('''#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define SPARSE_REQUIRE assert
''' + snippet + harness)
        exe = work / 'fields'
        subprocess.run([args.cc, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', program, '-o', exe],
                       check=True)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    main()
