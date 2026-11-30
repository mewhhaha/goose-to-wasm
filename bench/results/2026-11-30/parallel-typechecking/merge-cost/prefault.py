#!/usr/bin/env python3
"""Measure and prefault the coordinator's writable pages during worker checking."""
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


replace('static int64_t lookahead(int64_t base,',
        Path(__file__).with_name('prefault.c').read_text() + '\nstatic int64_t lookahead(int64_t base,')
replace('''        native_detach();
        look_check(base, p, c, target, check, &look_state.predecessor);''', '''        native_detach();
        if (prelude_only) coordinator_prepare_pages();
        look_check(base, p, c, target, check, &look_state.predecessor);''')
replace('''    if (node == look_state.demand && look_state.pid > 0) {
        profile_state_parts''', '''    if (node == look_state.demand && look_state.pid > 0) {
        if (prelude_only) coordinator_finish_pages();
        profile_state_parts''')
args.output.write_text(s)
