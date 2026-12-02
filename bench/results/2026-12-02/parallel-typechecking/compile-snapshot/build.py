#!/usr/bin/env python3
"""Add per-table access tracking and guarded omission to the compile worker."""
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


anchor = "static LowerCheck lower_begin(int64_t base, GRef p, GRef c, int64_t function) {"
insert(anchor, Path(__file__).with_name("snapshot.c").read_text() + "\n" + anchor)
anchor = "    if (lower_ledger_enabled) lower_ledger_enter(p, c);"
insert(anchor, """    if (!lower_child && function == FOLLOWING_COMPILE && snapshot_start) {
        snapshot_demand();
        snapshot_dump('P');
    }
""" + anchor)
anchor = "    lower_capture_end(p, c, sample->function);"
insert(anchor, anchor + """
    if (!lower_child && sample->function == EFFECT_HEADERS) snapshot_mark();""")
anchor = "    if ((lower_cut < 0 && (function != 177 || !getenv(\"GOOSE_LOWER_STATE\"))) ||"
insert(anchor, """    if (!lower_child && function == EFFECT_HEADERS && getenv("GOOSE_LOWER_COW_WINDOW"))
        return (LowerCheck){.program = p, .checker = c, .base = base, .function = function, .start = delta_ns()};
""" + anchor)
anchor = "    lower_configure_transfers();\n    uint64_t began = delta_ns();\n    pid_t pid = fork();"
insert(anchor, """    lower_configure_transfers();
    const bool snapshot = lower_batch && !strncmp(lower_batch, "compile", strlen("compile"));
    if (snapshot) snapshot_setup(cut->program, cut->checker);
    uint64_t began = delta_ns();
    pid_t pid = fork();""")
anchor = '    if (pid != 0) {\n        fprintf(stderr, "LOWER_FORK'
insert(anchor, '    if (pid != 0) {\n        if (snapshot) snapshot_parent(pid);\n        fprintf(stderr, "LOWER_FORK')
anchor = "    lower_child = true;\n    first_delta_child = true;"
insert(anchor, anchor + "\n    if (snapshot) snapshot_child();")
anchor = 'if (lower_batch && !strcmp(lower_batch, "compile"))'
insert(anchor, 'if (snapshot)')
anchor = '    fprintf(stderr, "LOWER_WORK '
insert(anchor, "    snapshot_dump('W');\n" + anchor)
anchor = "static void lower_reap(void) {\n    if (!lower_worker) return;"
insert(anchor, "static void lower_reap(void) {\n    snapshot_demand();\n    if (!lower_worker) return;")
args.output.write_text(source)
