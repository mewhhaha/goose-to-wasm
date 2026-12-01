#!/usr/bin/env python3
"""Check selected bodies directly in the existing forked worker."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static void engine_lane_run_body(int64_t base, GRef p, GRef c, int64_t fn) {'
replace(anchor, Path(__file__).with_name('batch.c').read_text() + '\n' + anchor + '''
    const bool sample_batch = check_batch_selected(fn);
    CheckBatchSample batch_before;
    if (sample_batch) batch_before = check_batch_snapshot(p, c);''')
replace('''    effect_body_leave(p, c, fn, saved);
}''', '''    effect_body_leave(p, c, fn, saved);
    if (sample_batch) check_batch_note(p, c, fn, batch_before);
}''')
replace('''    g_fn145270(base, p, c, engine_target);
    transfer_worker_finish(p, c);''', '''    if (check_batch_count) check_batch_run(base, p, c);
    else g_fn145270(base, p, c, engine_target);
    transfer_worker_finish(p, c);''')
replace('''    transfer_configure();
    if (!engine_no_fork)''', '''    transfer_configure();
    check_batch_configure(p, c);
    if (!engine_no_fork)''')
replace('''    transfer_close();''', '''    transfer_close();
    free(check_batch_slots);
    check_batch_slots = NULL;''')
target.write_text(text)
