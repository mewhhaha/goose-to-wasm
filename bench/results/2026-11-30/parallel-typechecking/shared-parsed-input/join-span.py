#!/usr/bin/env python3
"""Measure the installed and ordered calls, and their remaining type-checking suffix."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('static void split_end(void);', 'static void split_end(void);\nstatic void join_suffix_end(void);')
point = 'g_v30=g_fn154719(g_base+4,g_v24,g_v25,g_v26,g_v27,g_v28,g_v29);'
replace(point, point + '\njoin_suffix_end();')
replace('static uint64_t prefix_began, split_pool_stop_ns;', '''static uint64_t prefix_began, split_pool_stop_ns;
static uint64_t join_began, join_ended;

static void join_suffix_end(void) {
    if (!join_ended) return;
    fprintf(stderr, "NATIVE_CHECK_SUFFIX %" PRIu64 "\\n", delta_ns() - join_ended);
    join_began = join_ended = 0;
}

static void join_report(void) {
    join_ended = delta_ns();
    fprintf(stderr, "NATIVE_CHECK_JOIN %" PRIu64 "\\n", join_ended - join_began);
}''')
replace('        demand_span.begin = 0;',
        '''        demand_span.begin = 0;
        if (getenv("GOOSE_NATIVE_JOIN_PROFILE")) join_began = delta_ns();''')
replace('    if (!look_state.enabled) return 0;\n    if (node == look_state.start) {',
        '''    if (!look_state.enabled) {
        if (node == demand_span.demand && join_began && !join_ended) {
            uint64_t start = join_began;
            join_began = 0;
            check(base, p, c, target);
            join_began = start;
            join_report();
            return -1;
        }
        return 0;
    }
    if (node == look_state.start) {''')
replace('        native_owner_close();\n        look_state.enabled = 0;\n        return -1;',
        '''        native_owner_close();
        look_state.enabled = 0;
        if (join_began) join_report();
        return -1;''')
args.output.write_text(source)
