#!/usr/bin/env python3
"""Trace one check_function declaration and the active backedge on the frozen build."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


begin = 'G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {'
replace(begin, 'static void cycle_check(GRef p, GRef c, int64_t fn, int backedge);\n' + begin +
        '\ncycle_check(g_s9538, g_s9539, g_s9540, 0);')
# First operation inside check_function's matching active-frame arm.
guard = 'if(g_v110){'
start = source.index(begin)
end = source.index('10884);', start)
fragment = source[start:end]
assert fragment.count(guard) == 1
fragment = fragment.replace(guard, guard + '\ncycle_check(g_s9538, g_s9539, g_s9540, 1);')
source = source[:start] + fragment + source[end:]
point = 'static void look_check(int64_t base, GRef p, GRef c, int64_t target, LeaseCheck check,'
replace(point, Path(__file__).with_name('cycle.c').read_text() + '\n' + point)
args.output.write_text(source)
