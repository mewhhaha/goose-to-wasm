#!/usr/bin/env python3
"""Count inherited arena pages that become private with the idle child alive."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static void engine_launch(int64_t base, GRef p, GRef c) {'
replace(anchor, Path(__file__).with_name('inventory.c').read_text() + '\n' + anchor)
replace('''    engine_lifetime_mark("launch");
    owner_lengths(p, c, engine_join->lengths);''', '''    engine_lifetime_mark("launch");
    engine_inventory_open(p, c);
    engine_inventory_mark("launch");
    owner_lengths(p, c, engine_join->lengths);''')
for mark, indent in (('launched', '    '), ('demand', '        '), ('returned', '        ')):
    old = f'{indent}engine_lifetime_mark("{mark}");'
    replace(old, old + f'\n{indent}engine_inventory_mark("{mark}");')
replace('''        engine_lifetime_mark("reaped");
        if (template_head_fd >= 0)''', '''        engine_lifetime_mark("reaped");
        if (engine_inventory_fd >= 0) {
            SPARSE_REQUIRE(close(engine_inventory_fd) == 0);
            engine_inventory_fd = -1;
        }
        if (template_head_fd >= 0)''')
target.write_text(text)
