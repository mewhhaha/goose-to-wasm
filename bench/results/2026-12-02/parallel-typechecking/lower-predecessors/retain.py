#!/usr/bin/env python3
"""Screen the next Blot2 body on the already running lower checker."""
import argparse
from pathlib import Path


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path)
p.add_argument("out", type=Path)
p.add_argument("--standalone", action="store_true", help="Also allow a direct compile worker")
args = p.parse_args()
text = args.source.read_text()


def insert(before, after):
    global text
    assert text.count(before) == 1, before
    text = text.replace(before, after)


insert("    LOWER_OWNED = 548125,", "    LOWER_OWNED = 548125,\n    FOLLOWING_COMPILE = 660668,")
insert("    return function == LOWER || function == LOWER_OWNED || function == ALL_BINDINGS ||",
       "    return function == LOWER || function == LOWER_OWNED || function == FOLLOWING_COMPILE ||\n"
       "        function == ALL_BINDINGS ||")
if args.standalone:
    insert('    if (lower_batch && !strcmp(lower_batch, "siblings")) {',
           '''    if (lower_batch && !strcmp(lower_batch, "compile")) {
        g_fn145270(cut->base, p, c, FOLLOWING_COMPILE);
    } else if (lower_batch && !strcmp(lower_batch, "siblings")) {''')
insert("    } else {\n        g_fn145270(cut->base, p, c, LOWER);\n    }",
       "    } else {\n        g_fn145270(cut->base, p, c, LOWER);\n"
       "        if (getenv(\"GOOSE_LOWER_CONTINUE_COMPILE\"))\n"
       "            g_fn145270(cut->base, p, c, FOLLOWING_COMPILE);\n    }")
insert("        if (function != LOWER) return;",
       """        if (function != LOWER &&
            (function != FOLLOWING_COMPILE || !getenv("GOOSE_LOWER_CONTINUE_COMPILE"))) return;""")
insert("    {.function = LOWER},", "    {.function = LOWER}, {.function = FOLLOWING_COMPILE},")
args.out.write_text(text)
