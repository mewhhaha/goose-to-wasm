#!/usr/bin/env python3
"""Fork a frozen Blot2 body at a selected checker cut."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old!r}')
    text = text.replace(old, new)


body = ('G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,'
        'g_t1515 g_s9539,g_t5 g_s9540) {')
replace(body, '''static bool engine_lane_check(int64_t base, GRef p, GRef c, int64_t fn);
static void engine_ordered_body(int64_t g_base, g_t354 g_s9538, g_t1515 g_s9539, g_t5 g_s9540);
''' + body + '''
    if (!engine_lane_check(g_base, g_s9538, g_s9539, g_s9540))
        engine_ordered_body(g_base, g_s9538, g_s9539, g_s9540);
}

static void engine_ordered_body(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {''')
signature = ('G_L94128 g_t0 g_fn94128(int64_t g_base,g_t354 g_s8694,'
             'g_t1515 g_s8695,g_t5 g_s8696) {')
replace(signature, 'static void engine_signature_cut(int64_t base, GRef p, GRef c, int64_t fn);\n' + signature)
start = text.index(signature)
end = text.index('\ng_return:;\nreturn;\n}', start)
text = text[:end] + '\ng_return:;\nengine_signature_cut(g_base, g_s8694, g_s8695, g_s8696);\nreturn;\n}' + text[end + len('\ng_return:;\nreturn;\n}'):]
anchor = 'static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,'
replace(anchor, Path(__file__).with_name('engine-lane.c').read_text() + '\n' + anchor)
output.write_text(text)
