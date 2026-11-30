#!/usr/bin/env python3
"""Retire saved trace exits after joining inside an active function."""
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


mark = 'static void native_owner_finish(GRef p, GRef c, int side) {'
replace(mark, '''static int32_t closed_owner_depth;
static int64_t closed_owner_tag[OWN_DEPTH], closed_owner_function[OWN_DEPTH];

static bool retire_owner_event(int64_t tag, int64_t fn) {
    if (!closed_owner_depth || owned_side >= 0) return false;
    int32_t above = closed_owner_depth - 1;
    assert(closed_owner_tag[above] == tag);
    if (tag == 2 || tag == 10 || tag == 12)
        assert(closed_owner_function[above] == fn);
    closed_owner_depth = above;
    return true;
}

''' + mark)
mark = '        fprintf(stderr, "LIVE_OPEN_ANCESTORS %d", t->depth);'
replace(mark, '''        assert(!closed_owner_depth);
        closed_owner_depth = t->depth;
        for (int32_t i = 0; i < t->depth; i++) {
            OwnedEvent *event = &t->events[t->stack[i]];
            closed_owner_tag[i] = event->category + 1;
            closed_owner_function[i] = event->function;
        }
''' + mark)
mark = '    if (!owner_tracking) abort();'
replace(mark, '    if (retire_owner_event(event, function)) return;\n' + mark)
args.output.write_text(s)
