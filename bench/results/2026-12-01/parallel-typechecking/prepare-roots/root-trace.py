#!/usr/bin/env python3
"""Trace writes and body entry versions of the prepare root inputs."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


needle = "G_L52196 g_t0 g_fn52196(int64_t g_base,g_t1515 g_s8111,g_t5 g_s8112,g_t5 g_s8113) {"
start = source.index(needle)
end = source.index("#endif", start)
function = source[start:end]
hook = "g_return:;"
assert function.count(hook) == 1
changed = function.replace(hook, hook + "\nprepare_root_watch(g_s8111, g_s8112, g_s8113);")
replace(function, "static void prepare_root_watch(GRef c, int64_t value, int64_t head);\n" + changed)
old = "static int native_owner_frame_fast(int64_t tag, int64_t fn)"
assert source.count(old) == 2
source = source.replace(old, old[:-1] + ", GRef c)")
replace("native_owner_frame_fast(g_s8795, g_s8796)",
        "native_owner_frame_fast(g_s8795, g_s8796, g_s8794)")
needle = "static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {"
replace(needle, """static void prepare_root_boundary(GRef c, int64_t tag, int64_t fn, bool after);
""" + needle)
needle = """    if (root_input && owned_side == WORKER) transfer_root_input(tag, fn);"""
replace(needle, """    prepare_root_boundary(c, tag, fn, false);
""" + needle + """
    prepare_root_boundary(c, tag, fn, true);""")
needle = "static void stream_prepare(GRef p) {"
replace(needle, Path(__file__).with_name("root-trace.c").read_text() + "\n" + needle)
needle = '    const char *option = getenv("GOOSE_NATIVE_CHECKPOINT_STREAM");'
replace(needle, needle + """
    prepare_root_watching = getenv("GOOSE_NATIVE_PREPARE_ROOT_TRACE") != NULL;""")
args.output.write_text(source)
