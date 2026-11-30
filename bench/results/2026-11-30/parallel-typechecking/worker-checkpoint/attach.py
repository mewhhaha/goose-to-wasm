#!/usr/bin/env python3
"""Measure and optionally map whole worker pages into canonical append ranges."""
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


mark = 'static void state_syntax(void) {'
replace(mark, Path(__file__).with_name('attach.c').read_text() + '\n' + mark)
mark = '    uint64_t t2 = delta_ns();\n    live_install_node_prefix(live_projected,'
replace(mark, '''    if (getenv("GOOSE_NATIVE_CHECKPOINT_ATTACH"))
        checkpoint_attach(T_P_nodes, map, sizeof(LiveNode), (uint8_t *)live_projected, prior.data);
''' + mark)
mark = '''    StateRows out = state_size(table, sizeof(LiveNode), state.final[domain]);
    live_install_node_prefix((LiveNode *)out.data,'''
replace(mark, '''    StateRows out = state_size(table, sizeof(LiveNode), state.final[domain]);
    if (getenv("GOOSE_NATIVE_CHECKPOINT_ATTACH"))
        checkpoint_attach(table, m, sizeof(LiveNode), out.data, state.before[table].data);
    live_install_node_prefix((LiveNode *)out.data,''')
args.output.write_text(s)
