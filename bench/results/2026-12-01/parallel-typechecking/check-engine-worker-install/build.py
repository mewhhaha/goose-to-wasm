#!/usr/bin/env python3
"""Place the receipt publisher and guarded install at one checker body boundary."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static void effect_body_enter(int64_t fn, int64_t *saved);'
replace(anchor, Path(__file__).with_name('transfer.c').read_text() + '\n' + anchor)
replace('''    effect_body_enter(fn, &saved);
    engine_lane_run_body_original(base, p, c, fn);
    effect_body_leave(p, c, fn, saved);''', '''    effect_body_enter(fn, &saved);
    if (!transfer_try_install(p, c, fn)) {
        bool sending = transfer_begin(p, c, fn);
        engine_lane_run_body_original(base, p, c, fn);
        if (sending) transfer_publish(p, c);
    }
    effect_body_leave(p, c, fn, saved);''')
replace('''    effect_receipts_start();
    g_cpool_shutdown();''', '''    effect_receipts_start();
    transfer_configure();
    g_cpool_shutdown();''')
replace('''        effect_receipts_finish();
        fprintf(stderr, "LIVE_ENGINE_LANE_WINDOW''', '''        effect_receipts_finish();
        transfer_close();
        fprintf(stderr, "LIVE_ENGINE_LANE_WINDOW''')
output.write_text(text)
