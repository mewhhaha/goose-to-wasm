#!/usr/bin/env python3
"""Run the selected batch under the existing paired checker write recorder."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
batch = Path(__file__).with_name('batch.c').read_text()
header = batch[:batch.index('typedef struct {')].replace('static bool check_batch_recorded[CHECK_BATCH_LIMIT];\n', '')
configure = batch[batch.index('static void check_batch_configure'):batch.index('static CheckBatchSample check_batch_snapshot')]
run = batch[batch.index('static void check_batch_run'):]


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static void engine_lane_check_worker(int64_t base, GRef p, GRef c) {'
replace(anchor, header + configure + run + '\n' + anchor)
replace('    g_fn145270(base, p, c, engine_target);',
        '    if (check_batch_count) check_batch_run(base, p, c);\n    else g_fn145270(base, p, c, engine_target);')
replace('    owner_lengths(p, c, engine_join->lengths);\n    effect_receipts_start();',
        '    owner_lengths(p, c, engine_join->lengths);\n    check_batch_configure(p, c);\n    effect_receipts_start();')
target.write_text(text)
