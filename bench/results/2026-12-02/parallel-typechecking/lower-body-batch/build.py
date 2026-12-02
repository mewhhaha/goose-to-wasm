#!/usr/bin/env python3
"""Attach the retained lower-body worker to the frozen native checker."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()
prototype = Path(__file__).with_name("worker.c").read_text()


def insert(anchor, edit):
    global source
    assert source.count(anchor) == 1, anchor
    source = source.replace(anchor, edit)


check = "G_L145270 g_t0 g_fn145270(int64_t g_base,g_t354 g_s9538,g_t1515 g_s9539,g_t5 g_s9540) {"
insert(check, """typedef struct {
    GRef program, checker;
    int64_t base, function, frames, specs, types, effects, nodes, symbols, warnings, errors;
    uint64_t start;
} LowerCheck;
static LowerCheck lower_begin(int64_t base, GRef p, GRef c, int64_t function);
static void lower_finish(LowerCheck *check);
""" + check + """
LowerCheck lower_stamp __attribute__((cleanup(lower_finish))) =
    lower_begin(g_base, g_s9538, g_s9539, g_s9540);""")
exit_hook = "static GS_NORETURN void gs_end(int code) {\n    if (!gs_end_first()) gs_park();"
insert(exit_hook, "static void lower_reap(void);\n" + exit_hook + "\n    lower_reap();")
args.output.write_text(source + "\n" + prototype)
