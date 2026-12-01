#!/usr/bin/env python3
"""Track and guard the node pages inherited by the parallel checker."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static void engine_lane_check_worker(int64_t base, GRef p, GRef c) {'
replace(anchor, Path(__file__).with_name('node-pages.c').read_text() + '\n' + anchor)
replace('''    template_head_open();
    engine_split_pages(p, c);''', '''    engine_node_child();
    template_head_open();
    engine_split_pages(p, c);''')
replace('''    tape->finish = delta_ns();
    if (template_head_fd >= 0)''', '''    engine_node_dump("worker", true);
    tape->finish = delta_ns();
    if (template_head_fd >= 0)''')
replace('''    owner_lengths(p, c, engine_join->lengths);
    effect_receipts_start();''', '''    owner_lengths(p, c, engine_join->lengths);
    engine_node_configure(p, c);
    effect_receipts_start();''')
replace('''        engine_pid = fork();
        if (engine_pid == 0) {''', '''        engine_node_fork_advice(MADV_DONTFORK);
        engine_pid = fork();
        if (engine_pid != 0) engine_node_fork_advice(MADV_DOFORK);
        if (engine_pid == 0) {''')
replace('''    engine_join->launched = delta_ns();
    engine_lifetime_mark("launched");''', '''    engine_join->launched = delta_ns();
    engine_node_parent();
    engine_lifetime_mark("launched");''')
replace('''        engine_lifetime_mark("demand");
    }''', '''        engine_lifetime_mark("demand");
        engine_node_dump("demand", false);
    }''')
replace('''        engine_lifetime_mark("returned");
        engine_lane_reap();''', '''        engine_lifetime_mark("returned");
        engine_node_dump("returned", true);
        engine_lane_reap();''')
target.write_text(text)
