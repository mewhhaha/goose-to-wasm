#!/usr/bin/env python3
"""Verify a read-only root version for an early cloned body."""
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


needle = """G_L52364 g_t0 g_fn52364(int64_t g_base,g_t1515 g_s8118,g_t5 g_s8119,g_t5 g_s8120) {"""
start = source.index(needle)
end = source.index("#endif", start)
function = source[start:end]
hook = "g_v2=g_fn52141(g_base+0,g_v0,g_v1);"
assert function.count(hook) == 1
modified = function.replace(hook, hook + "\ng_v2=prepare_copy_root_head(g_s8118,g_s8120,g_v2);")
replace(function, "static int64_t prepare_copy_root_head(GRef c, int64_t source, int64_t head);\n" + modified)
needle = """static void alias_prepare_symbol_prefix(void);"""
replace(needle, needle + "\nstatic void verify_prepare_copy_root(void);")
needle = """    alias_prepare_symbol_prefix();"""
replace(needle, needle + "\n    verify_prepare_copy_root();")
needle = """static bool prepare_root_watching;"""
replace(needle, Path(__file__).with_name("copy-root.c").read_text() + "\n" + needle)
needle = """    load_prepare_body_roots();"""
replace(needle, needle + """
    if (getenv("GOOSE_NATIVE_PREPARE_COPY_ROOT")) {
        SPARSE_REQUIRE(prepare_body_root_count > 0);
        prepare_copy_root = stream_mapping(sizeof *prepare_copy_root);
        prepare_copy_root->first = -1;
    }""")
args.output.write_text(source)
