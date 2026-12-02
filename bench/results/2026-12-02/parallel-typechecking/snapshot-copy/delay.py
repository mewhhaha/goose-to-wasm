#!/usr/bin/env python3
"""Move first-image preparation out of the parser's parallel work."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def insert(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


signature = ("G_L154719 g_t1 g_fn154719(int64_t g_base,g_t354 g_s9647,g_t1 g_s9648,"
             "g_t321 g_s9649,g_t321 g_s9650,g_t321 g_s9651,g_t321 g_s9652)")
insert(signature + ";", "static void first_image_start_check(void);\n" + signature + ";")
insert(signature + " {", signature + " {\n    if (!g_s9648) first_image_start_check();")
insert("void pair_image_start(void) {\n    first_image_start();", """static void first_image_start_check(void) {
    if (getenv("GOOSE_FIRST_SNAPSHOT_IMAGE_AFTER_PARSE")) first_image_start();
}

void pair_image_start(void) {
    if (!getenv("GOOSE_FIRST_SNAPSHOT_IMAGE_AFTER_PARSE")) first_image_start();""")
args.output.write_text(source)
