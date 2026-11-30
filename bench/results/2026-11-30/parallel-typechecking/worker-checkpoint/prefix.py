#!/usr/bin/env python3
"""Match open ancestor allocations up to the selected body's entry."""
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


replace('static void publish_checkpoint(void);',
        '''static void publish_checkpoint(void);
static void begin_checkpoint(int32_t event);
static int32_t checkpoint_entry = -1;''')
mark = '        out->stack[out->depth++] = idx;'
replace(mark, mark + '''
        if (owned_side == WORKER && tag == 1 && fn == checkpoint_stop) begin_checkpoint(idx);''')
mark = '    if (side == PREDECESSOR && t->depth) {'
replace(mark, '''    int64_t boundary[O_COUNT];
    if (checkpoint_stop >= 0 && side == PREDECESSOR)
        owner_lengths(p, c, boundary);
''' + mark)
mark = '''            fprintf(stderr, " %" PRId64, event->function);
            event->category = -1;
        }
        fputc('\\n', stderr);
    }
    if (side == WORKER'''
replace(mark, '''            fprintf(stderr, " %" PRId64, event->function);
            if (checkpoint_stop >= 0) {
                event->category += 100;
                memcpy(event->end, boundary, sizeof boundary);
            } else event->category = -1;
        }
        fputc('\\n', stderr);
    }
    if (side == WORKER''')
mark = '''        fprintf(stderr, "LIVE_CHECKPOINT_ANCESTORS %d", t->depth);
        while (t->depth) {'''
replace(mark, '''        fprintf(stderr, "LIVE_CHECKPOINT_ANCESTORS %d", t->depth);
        assert(checkpoint_entry >= 0 && checkpoint_entry < t->count);
        OwnedEvent *selected = &t->events[checkpoint_entry];
        OwnedEvent *parent = &t->events[t->stack[t->depth - 1]];
        assert(parent->last == checkpoint_entry);
        int32_t before = -1, child = parent->first;
        while (child >= 0 && child != checkpoint_entry) {
            before = child;
            child = t->events[child].next;
        }
        assert(child == checkpoint_entry);
        parent->last = before;
        if (before < 0) parent->first = -1;
        else t->events[before].next = -1;
        while (t->depth) {''')
mark = '''            fprintf(stderr, " %" PRId64, event->function);
            event->category = -1;
        }
        fputc('\\n', stderr);
    }
    assert(t->depth == 0);'''
replace(mark, '''            fprintf(stderr, " %" PRId64, event->function);
            event->category += 100;
            memcpy(event->end, selected->begin, sizeof event->end);
        }
        fputc('\\n', stderr);
    }
    assert(t->depth == 0);''')
mark = '''    DeltaProgram p;
    DeltaChecker c;
    SparseDiff tables[DELTA_TABLES];'''
replace(mark, '''    DeltaProgram p, checkpoint_p;
    DeltaChecker c, checkpoint_c;
    SparseDiff tables[DELTA_TABLES];''')
mark = '\nstatic void publish_checkpoint(void) {'
replace(mark, '''
static void begin_checkpoint(int32_t event) {
    SPARSE_REQUIRE(checkpoint_entry < 0);
    checkpoint_entry = event;
    memcpy(&native_shared->checkpoint_p, g_address(checkpoint_program), sizeof(DeltaProgram));
    memcpy(&native_shared->checkpoint_c, g_address(checkpoint_checker), sizeof(DeltaChecker));
}
''' + mark)
mark = '    DeltaProgram worker_p = native_shared->p;\n    DeltaChecker worker_c = native_shared->c;'
replace(mark, mark + '''
    const DeltaProgram *check_p = checkpoint_stop < 0 ? &sparse_p : &native_shared->checkpoint_p;
    const DeltaChecker *check_c = checkpoint_stop < 0 ? &sparse_c : &native_shared->checkpoint_c;''')
s = s.replace('#define P(field) worker_p.P_##field = sparse_p.P_##field', '#define P(field) worker_p.P_##field = check_p->P_##field')
s = s.replace('#define C(field) worker_c.C_##field = sparse_c.C_##field', '#define C(field) worker_c.C_##field = check_c->C_##field')
replace('memcmp(&worker_##k.f, &sparse_##k.f, sizeof worker_##k.f)',
        'memcmp(&worker_##k.f, &check_##k->f, sizeof worker_##k.f)')
replace('''    SPARSE_REQUIRE(!memcmp(&worker_p, &sparse_p, sizeof worker_p) &&
                   !memcmp(&worker_c, &sparse_c, sizeof worker_c));''',
        '''    SPARSE_REQUIRE(!memcmp(&worker_p, check_p, sizeof worker_p) &&
                   !memcmp(&worker_c, check_c, sizeof worker_c));''')
args.output.write_text(s)
