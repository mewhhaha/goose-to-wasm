#!/usr/bin/env python3
"""Measure which completed ancestor fields the future check requires."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


start = 'G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {'
replace(start, 'static void frontier_finish(GRef p, GRef c, int64_t fn);\n' + start)
a = value.index(start)
b = value.index('\n#endif', a)
finish = 'g_return:;\nreturn;\n}'
section = value[a:b]
assert section.count(finish) == 1
value = value[:a] + section.replace(finish,
    'g_return:;\nfrontier_finish(g_s9538, g_s9539, g_s9540);\nreturn;\n}') + value[b:]
point = 'static int64_t lookahead(int64_t base, GRef p, GRef c, int64_t node, int64_t target,\n                         LeaseCheck check) {'
replace(point, Path(__file__).with_name('frontier.c').read_text() + '\n' + point)
replace('        root_trace_program = p;', '        root_trace_program = p;\n        frontier_begin(p, c, node);')
output.write_text(value)
