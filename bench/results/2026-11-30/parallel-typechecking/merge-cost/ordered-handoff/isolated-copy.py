#!/usr/bin/env python3
"""Give the worker its own copies of hot tables across the fork boundary."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace('static void prepare_worker_pages(GRef p, GRef c);', '''static void prepare_worker_pages(GRef p, GRef c);
static bool isolate_worker_pages(GRef p, GRef c);
static void finish_worker_isolation(bool parent);''')
replace('''    if (early_frontend) {
        if (!early_child) {
            second_worker = early_pid;''', '''    bool isolated = worker_pages_enabled && getenv("GOOSE_NATIVE_WORKER_ISOLATE") &&
                    isolate_worker_pages(p, c);
    if (early_frontend) {
        if (!early_child) {
            second_worker = early_pid;''')
replace('''        if (second_worker != 0) {
            if (copied[0] >= 0) {''', '''        if (second_worker != 0) {
            if (isolated) finish_worker_isolation(true);
            if (copied[0] >= 0) {''')
replace('''    if (worker_pages_enabled) prepare_worker_pages(p, c);
    if (copied[1] >= 0) {''', '''    if (isolated) finish_worker_isolation(false);
    else if (worker_pages_enabled) prepare_worker_pages(p, c);
    if (copied[1] >= 0) {''')
replace('''    HugeExtent extent;
    int copied;
} WorkerCopy;''', '''    HugeExtent extent;
    bool keep_mapping, copied;
    void *temporary;
} WorkerCopy;

enum { copy_jobs = 4, copy_limit = copy_jobs + HUGE_TABLE_COUNT };
static WorkerCopy isolated_extents[copy_limit];
static size_t isolated_extent_count;''')
replace('''    memcpy((void *)start, (const void *)first, bytes);
    void *new = mremap''', '''    memcpy((void *)start, (const void *)first, bytes);
    if (task->keep_mapping) {
        task->temporary = (void *)start;
        task->copied = true;
        return NULL;
    }
    void *new = mremap''')
replace('''static void copy_worker_pages(GRef p, GRef c) {
    enum { jobs = 4, limit = jobs + HUGE_TABLE_COUNT };
    WorkerCopy tasks[limit] = {0};
    pthread_t workers[limit];
    bool started[limit] = {0};''', '''static void copy_worker_pages(GRef p, GRef c, bool keep) {
    WorkerCopy tasks[copy_limit] = {0};
    pthread_t workers[copy_limit];
    bool started[copy_limit] = {0};''')
replace('size_t parts = table == 0 && windows >= jobs ? jobs : 1;',
        'size_t parts = table == 0 && windows >= copy_jobs ? copy_jobs : 1;')
replace('''            tasks[n++].extent = (HugeExtent){extent.first + first * huge_bytes,
                                            extent.first + end * huge_bytes};''', '''            tasks[n++] = (WorkerCopy){
                .extent = {extent.first + first * huge_bytes, extent.first + end * huge_bytes},
                .keep_mapping = keep,
            };''')
replace('''    fprintf(stderr, "LIVE_WORKER_COPY %zu %zu %" PRIu64 "\\n", n, copied, delta_ns() - start);
}''', '''    if (keep) {
        memcpy(isolated_extents, tasks, n * sizeof *tasks);
        isolated_extent_count = n;
    }
    fprintf(stderr, "%s %zu %zu %" PRIu64 "\\n",
            keep ? "LIVE_ISOLATED_COPY" : "LIVE_WORKER_COPY", n, copied, delta_ns() - start);
}

static size_t worker_copy_bytes(const WorkerCopy *task) {
    return task->extent.end - task->extent.first;
}

static void finish_worker_isolation(bool parent) {
    for (size_t i = 0; i < isolated_extent_count; ++i) {
        const WorkerCopy *task = &isolated_extents[i];
        size_t bytes = worker_copy_bytes(task);
        void *original = (void *)task->extent.first;
        if (parent) {
            SPARSE_REQUIRE(madvise(original, bytes, MADV_DOFORK) == 0);
            SPARSE_REQUIRE(munmap(task->temporary, bytes) == 0);
        } else {
            SPARSE_REQUIRE(mremap(task->temporary, bytes, bytes,
                                  MREMAP_MAYMOVE | MREMAP_FIXED, original) == original);
        }
    }
    isolated_extent_count = 0;
}

static bool isolate_worker_pages(GRef p, GRef c) {
    copy_worker_pages(p, c, true);
    size_t hidden = 0;
    for (; hidden < isolated_extent_count; ++hidden) {
        const WorkerCopy *task = &isolated_extents[hidden];
        if (!task->copied || madvise((void *)task->extent.first, worker_copy_bytes(task),
                                    MADV_DONTFORK) != 0) break;
    }
    if (hidden == isolated_extent_count) return hidden != 0;
    for (size_t i = 0; i < isolated_extent_count; ++i) {
        const WorkerCopy *task = &isolated_extents[i];
        size_t bytes = worker_copy_bytes(task);
        if (i < hidden) SPARSE_REQUIRE(madvise((void *)task->extent.first, bytes, MADV_DOFORK) == 0);
        if (task->temporary) SPARSE_REQUIRE(munmap(task->temporary, bytes) == 0);
    }
    isolated_extent_count = 0;
    return false;
}''')
replace('copy_worker_pages(p, c);', 'copy_worker_pages(p, c, false);')
args.output.write_text(source)
