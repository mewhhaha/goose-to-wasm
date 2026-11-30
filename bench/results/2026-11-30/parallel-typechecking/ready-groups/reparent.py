#!/usr/bin/env python3
"""Use the live caller frame when joining an inner checked call."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


mark = 'static void state_scope_names(uint8_t *row);'
replace(mark, '''static int64_t live_worker_root = -1;
static int64_t live_ordered_path = -1;
''' + mark)
replace('''    case T_C_need_frames: R(0, NODES); R(8, FRAMES); break;''',
        '''    case T_C_need_frames: {
        int64_t function = cell64(r, 0), parent = cell64(r, 8);
        R(0, NODES);
        if (function == live_worker_root && parent == sparse_c.C_need_path)
            live_set_word(r, 8, live_ordered_path);
        else R(8, FRAMES);
        break;
    }''')
replace('''    state.c = c;
    for (int table = 0; table < DELTA_TABLES; table++)''',
        '''    state.c = c;
    live_ordered_path = ((DeltaChecker *)g_address(c))->C_need_path;
    for (int table = 0; table < DELTA_TABLES; table++)''')
replace('''        look_state.start = -1;
        peer_at_demand''',
        '''        look_state.start = -1;
        live_worker_root = look_state.callee;
        peer_at_demand''')
replace('    while (count > cap) cap *= 2;',
        '    if (count > cap) while (cap < 2 * count) cap *= 2;')
args.output.write_text(s)
