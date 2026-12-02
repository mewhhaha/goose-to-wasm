#!/usr/bin/env python3
"""Start compile at effectHeaders entry and lower at its ordered return."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def insert(before, after):
    global source
    assert source.count(before) == 1, before
    source = source.replace(before, after)


anchor = 'static bool lower_body(int64_t function) {'
insert(anchor, '''static void lower_launch(const LowerCheck *cut);
static pid_t staggered_compile;
static bool staggered_lower, staggered_transfers;

static bool staggered(void) {
    return lower_batch && !strncmp(lower_batch, "compile-stagger", strlen("compile-stagger"));
}

static bool staggered_training(void) {
    return lower_batch && !strcmp(lower_batch, "compile-stagger-track");
}

''' + anchor)
anchor = '''    if (!lower_child && function == FOLLOWING_COMPILE && snapshot_start) {'''
insert(anchor, '''    if (!lower_child && function == EFFECT_HEADERS && !first_delta_child && !delta_child) {
        snapshot_mark();
        if (staggered() && !lower_attempted) {
            const LowerCheck cut = {.program = p, .checker = c, .base = base, .function = function};
            lower_launch(&cut);
        }
    }
''' + anchor)
insert('    if (!lower_child && sample->function == EFFECT_HEADERS) snapshot_mark();\n', '')
anchor = '''    if (!lower_child && !lower_attempted && sample->function == lower_cut) lower_launch(sample);'''
insert(anchor, '''    if (!lower_child && sample->function == lower_cut) {
        if (staggered() && lower_attempted && !staggered_training()) {
            staggered_lower = true;
            memset(snapshot_tables, 0, sizeof snapshot_tables);
            snapshot_range_count = 0;
            lower_launch(sample);
        } else if (!lower_attempted) {
            lower_launch(sample);
        }
    }''')
anchor = '''    snapshot_tracking = !strcmp(lower_batch, "compile-track") ||
                        !strcmp(lower_batch, "compile-track-lower");'''
insert(anchor, '''    snapshot_tracking = !strcmp(lower_batch, "compile-track") ||
                        !strcmp(lower_batch, "compile-track-lower") || staggered_training();''')
anchor = '''    if (omit && snapshot_plan(getenv("GOOSE_LOWER_COW_PLAN"))) {'''
insert(anchor, '''    const char *path = staggered() && !staggered_lower ? "GOOSE_LOWER_STAGGER_PLAN" : "GOOSE_LOWER_COW_PLAN";
    if (omit && snapshot_plan(getenv(path))) {''')
anchor = '''    lower_configure_transfers();
    const bool snapshot ='''
insert(anchor, '''    if (!staggered() || !staggered_transfers) lower_configure_transfers();
    staggered_transfers = true;
    const bool snapshot =''')
anchor = '''        fprintf(stderr, "LOWER_FORK %" PRId64 " %" PRIu64 " %" PRIu64 " %d\\n",
                cut->function, began, delta_ns(), pid > 0);
        lower_worker = pid > 0 ? pid : 0;'''
insert(anchor, '''        if (staggered() && !staggered_lower) {
            fprintf(stderr, "LOWER_STAGGER_FORK %" PRIu64 " %" PRIu64 " %d\\n",
                    began, delta_ns(), pid > 0);
            staggered_compile = pid > 0 ? pid : 0;
        } else {
            fprintf(stderr, "LOWER_FORK %" PRId64 " %" PRIu64 " %" PRIu64 " %d\\n",
                    cut->function, began, delta_ns(), pid > 0);
            lower_worker = pid > 0 ? pid : 0;
        }''')
anchor = '''        const int64_t target = !strcmp(lower_batch, "compile-track-lower") ? LOWER : FOLLOWING_COMPILE;'''
insert(anchor, '''        const int64_t target = staggered_lower || !strcmp(lower_batch, "compile-track-lower") ? LOWER : FOLLOWING_COMPILE;''')
anchor = '''    if (!lower_worker) return;
    int status;
    pid_t result;
    do { result = waitpid(lower_worker, &status, 0); } while (result < 0 && errno == EINTR);
    lower_worker = 0;
    fprintf(stderr, "LOWER_REAP %d\\n", result < 0 ? -1 : status);'''
insert(anchor, '''    if (!lower_worker && !staggered_compile && !staggered_transfers) return;
    const pid_t workers[] = {lower_worker, staggered_compile};
    int status = 0;
    for (size_t i = 0; i < sizeof workers / sizeof *workers; ++i) {
        if (!workers[i]) continue;
        int current;
        pid_t result;
        do { result = waitpid(workers[i], &current, 0); } while (result < 0 && errno == EINTR);
        if (result < 0) status = -1;
        else if (current && !status) status = current;
    }
    lower_worker = staggered_compile = 0;
    staggered_transfers = false;
    fprintf(stderr, "LOWER_REAP %d\\n", status);''')
args.output.write_text(source)
