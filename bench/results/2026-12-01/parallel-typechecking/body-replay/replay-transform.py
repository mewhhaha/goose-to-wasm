#!/usr/bin/env python3
"""Wire the live body replay into the pinned ordered-checker prototype."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('replay', type=Path)
parser.add_argument('footprint', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('''G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {''',
        '''static bool replay_skip_body(GRef p, GRef c, int64_t fn);
G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {''')
replace('''g_fn96219(g_base+0,g_v14,g_v15,g_v16,g_v17);
}
}else{
}
g_t354 g_v18=g_s9538;''',
        '''g_fn96219(g_base+0,g_v14,g_v15,g_v16,g_v17);
if (replay_skip_body(g_v14, g_v15, g_v17)) goto g_return;
}
}else{
}
g_t354 g_v18=g_s9538;''')
replace('static int reverse_role(void) {',
        '''static void replay_mark_entry(GRef p, GRef c, const int64_t *at);
static void replay_sender_leave(GRef p, GRef c, const OwnedEvent *event);
static int reverse_role(void) {''')
replace('''        if (reverse_node_patch) reverse_read_patch(owner_table(p, c, T_P_nodes));
        return;''',
        '''        if (reverse_node_patch) reverse_read_patch(owner_table(p, c, T_P_nodes));
        replay_mark_entry(p, c, lengths);
        return;''')
replace('''    if (role == 0) reverse_publish_patch(publish_nodes);''',
        '''    if (role == 0) {
        reverse_publish_patch(publish_nodes);
        replay_sender_leave(checkpoint_program, checkpoint_checker, event);
    }''')
header = args.replay.read_text().replace('#include "footprint.h"', args.footprint.read_text())
header += '''
static void replay_mark_entry(GRef p, GRef c, const int64_t *at) {
    if (replay_packet) replay_packet->valid = replay_sender_entry(p, c, at);
}
'''
replace('static void stream_prepare(GRef p) {', header + '''
static void stream_prepare(GRef p) {''')
replace('''    reverse_init_patch();
    reverse_slice_enabled''',
        '''    reverse_init_patch();
    replay_init();
    reverse_slice_enabled''')
args.output.write_text(source)
