#!/usr/bin/env python3
"""Publish a checked group at its return inside a larger worker traversal."""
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


mark = 'static void native_owner_event(int64_t tag, int64_t fn, const int64_t *lengths) {'
replace(mark, '''static int64_t checkpoint_stop = -1, checkpoint_root = -1;
static GRef checkpoint_program, checkpoint_checker;
static void publish_checkpoint(void);

''' + mark)
mark = '        if (event->start_ns) event->end_ns = delta_ns();'
replace(mark, mark + '''
        if (owned_side == WORKER && tag == 2 && fn == checkpoint_stop)
            publish_checkpoint();''')
mark = '    assert(t->depth == 0);\n    uint64_t then = delta_ns();'
replace(mark, '''    if (side == WORKER && checkpoint_stop >= 0 && t->depth) {
        fprintf(stderr, "LIVE_CHECKPOINT_ANCESTORS %d", t->depth);
        while (t->depth) {
            OwnedEvent *event = &t->events[t->stack[--t->depth]];
            fprintf(stderr, " %" PRId64, event->function);
            event->category = -1;
        }
        fputc('\\n', stderr);
    }
''' + mark)
mark = 'static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,'
replace(mark, Path(__file__).with_name('checkpoint.c').read_text() + '\n' + mark)
mark = '        live_worker_root = look_state.callee;'
replace(mark, mark + '''
        checkpoint_schedule(p);''')
mark = '        peer_create(look_state.callee, target, look_len(program->f4), look_len(program->f5), look_len(program->f11));'
replace(mark, '''        int64_t future = checkpoint_root >= 0 ? checkpoint_root : look_state.callee;
        peer_create(future, target, look_len(program->f4), look_len(program->f5), look_len(program->f11));''')
mark = '            look_check(base, p, c, look_state.callee, check, look_state.result);'
replace(mark, '''            if (checkpoint_root >= 0) {
                checkpoint_program = p;
                checkpoint_checker = c;
                look_check(base, p, c, checkpoint_root, check, look_state.result);
                fprintf(stderr, "LIVE_CHECKPOINT_MISSED %" PRId64 "\\n", checkpoint_stop);
                _exit(85);
            }
''' + mark)
args.output.write_text(s)
