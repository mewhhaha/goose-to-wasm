#!/usr/bin/env python3
"""Keep prefix expansion counts and intern checked metadata by canonical node."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('c->C_expansion_nodes += native_shared->c.C_expansion_nodes - sparse_c.C_expansion_nodes;',
        'c->C_expansion_nodes += native_shared->c.C_expansion_nodes - check_c->C_expansion_nodes;')
mark = 'static void state_complete_maps(void) {'
replace(mark, Path(__file__).with_name('extra.c').read_text() + '\n' + mark + '''
    if (checkpoint_stop >= 0) checkpoint_alias_extras();''')
args.output.write_text(s)
