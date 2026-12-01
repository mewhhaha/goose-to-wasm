#!/usr/bin/env python3
"""Prefault one sparse file before the two independent worker forks."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('    g_initialize();g_fn3(g_global_regions);',
        '    extern void pair_image_start(void);\n'
        '    g_initialize();\n'
        '    pair_image_start();\n'
        '    g_fn3(g_global_regions);')
replace('    size_t mirror_offset;\n    uint8_t *guard_view;',
        '    size_t mirror_offset, table;\n    uint8_t *guard_view;')
replace('.keep = r->keep + first, .populated = populated,',
        '.keep = r->keep + first, .populated = populated, .table = table,')
anchor = 'static bool open_launch_mirror(void) {'
implementation = Path(__file__).with_name('prime.c').read_text()
implementation = implementation.replace('static void pair_image_start(void)', 'void pair_image_start(void)')
replace(anchor, implementation + '\n' + anchor + '\n    if (pair_image_use()) return true;')
# The asynchronous stage runs after fork. Only the coordinator can
# consume a pthread handle created during startup.
replace('if (!plan || !mode) return;',
        'if (!plan || !mode || getenv("GOOSE_EARLY_ASYNC_SNAPSHOT")) return;')
target.write_text(text)
