#!/usr/bin/env python3
"""Test a guarded body-exit rewind of the checker's integer-list arena."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


probe = '''typedef struct {
    uint8_t *prefix;
    int64_t length;
} ScratchMark;
static ScratchMark scratch_mark(GRef p, GRef c, int64_t fn);
static void scratch_rewind(GRef p, GRef c, int64_t fn, ScratchMark mark);
'''
anchor = 'static void effect_body_enter(int64_t fn, int64_t *saved);'
replace(anchor, probe + anchor)
replace('''    effect_body_enter(fn, &saved);
    engine_lane_run_body_original(base, p, c, fn);
    effect_body_leave(p, c, fn, saved);''', '''    effect_body_enter(fn, &saved);
    ScratchMark mark = scratch_mark(p, c, fn);
    engine_lane_run_body_original(base, p, c, fn);
    scratch_rewind(p, c, fn, mark);
    effect_body_leave(p, c, fn, saved);''')
anchor = 'static void effect_receipts_start(void) {'
replace(anchor, Path(__file__).with_name('trim.c').read_text() + '\n' + anchor)
output.write_text(text)
