#!/usr/bin/env python3
"""Match completed allocation events while preserving the ordered active stack."""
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


replace('''    OwnedTape *t = &owned->side[side];
    assert(t->depth == 0);
    uint64_t then = delta_ns();''', '''    OwnedTape *t = &owned->side[side];
    if (side == PREDECESSOR && t->depth) {
        // The join may be inside a body that did not exist on the worker's
        // stack. Match only completed events from that body.
        fprintf(stderr, "LIVE_OPEN_ANCESTORS %d", t->depth);
        while (t->depth) {
            OwnedEvent *event = &t->events[t->stack[--t->depth]];
            fprintf(stderr, " %" PRId64, event->function);
            event->category = -1;
        }
        fputc('\\n', stderr);
    }
    assert(t->depth == 0);
    uint64_t then = delta_ns();''')
replace('''        const OwnedEvent *e = &t->events[i];
        bool stable = e->function < nodes;''', '''        const OwnedEvent *e = &t->events[i];
        if (e->category < 0) continue;
        bool stable = e->function < nodes;''')
args.output.write_text(s)
