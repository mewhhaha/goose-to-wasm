#!/usr/bin/env python3
"""Add the specialization-local emitter summary to the generated checker."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


pack = ("G_L143979 g_t5 g_fn143979(int64_t g_base,g_t354 g_s9513,"
        "g_t1515 g_s9514,g_t5 g_s9515,g_t321 g_s9516) {")
replace(
    pack,
    """static int emitter_peer_enabled(int64_t function);
static int64_t pack_emitter(int64_t base, GRef p, GRef c, int64_t function, GRef packet);
static g_t1 read_emitter(int64_t base, GRef p, GRef c, int64_t function, int64_t route);
""" + pack + """
if (emitter_peer_enabled(g_s9515))
    return pack_emitter(g_base, g_s9513, g_s9514, g_s9515, g_s9516);""",
)
install = ("G_L144292 g_t1 g_fn144292(int64_t g_base,g_t354 g_s9523,"
           "g_t1515 g_s9524,g_t5 g_s9525,g_t5 g_s9526) {")
replace(
    install,
    install + """
if (emitter_peer_enabled(g_s9525))
    return read_emitter(g_base, g_s9523, g_s9524, g_s9525, g_s9526);""",
)
point = "static pid_t stage_build_body(int64_t base, GRef p, GRef c, LeaseCheck check) {"
replace(point, Path(__file__).with_name("codec.c").read_text() + "\n" + point)
args.output.write_text(source)
