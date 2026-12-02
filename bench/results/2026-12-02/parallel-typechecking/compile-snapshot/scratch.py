#!/usr/bin/env python3
"""Give the child fresh anonymous backing above restored native watermarks."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = "static int snapshot_pipe[2] = {-1, -1};"
insert(anchor, anchor + """

typedef struct { void *base; size_t bytes; } SnapshotScratch;
static SnapshotScratch snapshot_scratch[1024];
static size_t snapshot_scratch_count;""")
anchor = "    snapshot_restorable = 0;\n}"
insert(anchor, """    snapshot_restorable = 0;
    for (size_t i = 0; i < snapshot_scratch_count; ++i) {
        const SnapshotScratch *range = &snapshot_scratch[i];
        SPARSE_REQUIRE(madvise(range->base, range->bytes, MADV_KEEPONFORK) == 0);
    }
    snapshot_scratch_count = 0;
}""")
anchor = "static void snapshot_setup(GRef p, GRef c) {"
insert(anchor, Path(__file__).with_name('retired-scratch.c').read_text() + "\n" + anchor)
anchor = """    const bool omit = !strcmp(lower_batch, "compile-omit") || !strcmp(lower_batch, "compile-idle-omit");
    if (snapshot_tracking || omit) snapshot_layout(p, c, snapshot_tracking);"""
insert(anchor, """    const bool omit = strstr(lower_batch, "-omit") != NULL;
    const bool wipe = strstr(lower_batch, "-wipe") != NULL;
    if (snapshot_tracking || omit || wipe) snapshot_layout(p, c, snapshot_tracking);""")
anchor = '    if (!strncmp(lower_batch, "compile-idle", strlen("compile-idle")))'
insert(anchor, '    if (wipe) snapshot_fresh_scratch();\n' + anchor)
args.output.write_text(source)
