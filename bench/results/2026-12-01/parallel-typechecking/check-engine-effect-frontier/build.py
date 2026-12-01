#!/usr/bin/env python3
"""Trace effect producers and their call-site consumers in the two checker lanes."""
from pathlib import Path
import sys


base, out = map(Path, sys.argv[1:])
text = base.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old!r}')
    text = text.replace(old, new)


note = 'G_L54486 g_t0 g_fn54486(int64_t g_base,g_t354 g_s8160,g_t1515 g_s8161,g_t5 g_s8162,g_t5 g_s8163) {'
replace(note, """static int64_t trace_effect_before(GRef p, GRef c, int64_t root);
static void trace_effect_after(GRef p, GRef c, int64_t root, int64_t kind, int64_t before);
static void ordered_note_effect(int64_t base, GRef p, GRef c, int64_t root, int64_t kind);
""" + note + """
    int64_t before = trace_effect_before(g_s8160, g_s8161, g_s8162);
    ordered_note_effect(g_base, g_s8160, g_s8161, g_s8162, g_s8163);
    if (before >= 0)
        trace_effect_after(g_s8160, g_s8161, g_s8162, g_s8163, before);
}
static void ordered_note_effect(int64_t g_base, GRef g_s8160, GRef g_s8161,
                                int64_t g_s8162, int64_t g_s8163) {""")
call = ('G_L103273 g_t0 g_fn103273(int64_t g_base,g_t354 g_s8883,g_t1515 g_s8884,'
        'g_t5 g_s8885,g_t5 g_s8886,g_t1518 g_s8887) {')
replace(call, '''static void trace_apply_effects(int64_t base, GRef p, GRef c, int64_t call,
                                int64_t callee, GRef args);
static void ordered_apply_effects(int64_t base, GRef p, GRef c, int64_t call,
                                  int64_t callee, GRef args);
''' + call + '''
    trace_apply_effects(g_base, g_s8883, g_s8884, g_s8885, g_s8886, g_s8887);
}
static void ordered_apply_effects(int64_t g_base, GRef g_s8883, GRef g_s8884,
                                  int64_t g_s8885, int64_t g_s8886, GRef g_s8887) {''')
anchor = 'static void engine_lane_check_worker(int64_t base, GRef p, GRef c) {'
replace(anchor, Path(__file__).with_name('effects.c').read_text() + '\n' + anchor)
out.write_text(text)
