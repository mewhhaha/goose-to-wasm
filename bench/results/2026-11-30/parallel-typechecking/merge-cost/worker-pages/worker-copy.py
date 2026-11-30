#!/usr/bin/env python3
"""Copy and replace the worker's inherited hot mappings in parallel."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('// Populate only complete inherited windows.', '''typedef struct {
    HugeExtent extent;
    int copied;
} WorkerCopy;

static void *copy_worker_extent(void *arg) {
    WorkerCopy *task = arg;
    uintptr_t first = task->extent.first;
    size_t bytes = task->extent.end - first;
    if (!bytes) return NULL;
    const size_t extra = huge_bytes;
    void *raw = mmap(NULL, bytes + extra, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (raw == MAP_FAILED) return NULL;
    uintptr_t start = ((uintptr_t)raw + huge_bytes - 1) & ~(uintptr_t)(huge_bytes - 1);
    size_t front = start - (uintptr_t)raw;
    size_t tail = extra - front;
    if (front) SPARSE_REQUIRE(munmap(raw, front) == 0);
    if (tail) SPARSE_REQUIRE(munmap((void *)(start + bytes), tail) == 0);
    madvise((void *)start, bytes, MADV_HUGEPAGE);
    memcpy((void *)start, (const void *)first, bytes);
    void *new = mremap((void *)start, bytes, bytes, MREMAP_MAYMOVE | MREMAP_FIXED, (void *)first);
    if (new == MAP_FAILED) SPARSE_REQUIRE(munmap((void *)start, bytes) == 0);
    else task->copied = 1;
    return NULL;
}

static void copy_worker_pages(GRef p, GRef c) {
    enum { jobs = 4, limit = jobs + HUGE_TABLE_COUNT };
    WorkerCopy tasks[limit] = {0};
    pthread_t workers[limit];
    bool started[limit] = {0};
    size_t n = 0;
    uint64_t start = delta_ns();
    for (size_t table = 0; table < HUGE_TABLE_COUNT; ++table) {
        HugeExtent extent = huge_extent(p, c, huge_tables[table]);
        if (extent.first >= extent.end) continue;
        size_t windows = (extent.end - extent.first) / huge_bytes;
        size_t parts = table == 0 && windows >= jobs ? jobs : 1;
        for (size_t part = 0; part < parts; ++part) {
            size_t first = windows * part / parts;
            size_t end = windows * (part + 1) / parts;
            tasks[n++].extent = (HugeExtent){extent.first + first * huge_bytes,
                                            extent.first + end * huge_bytes};
        }
    }
    for (size_t i = 1; i < n; ++i)
        started[i] = pthread_create(&workers[i], NULL, copy_worker_extent, &tasks[i]) == 0;
    for (size_t i = 0; i < n; ++i)
        if (!started[i]) copy_worker_extent(&tasks[i]);
    size_t copied = 0;
    for (size_t i = 0; i < n; ++i) {
        if (started[i]) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
        if (tasks[i].copied) copied += (tasks[i].extent.end - tasks[i].extent.first) / huge_bytes;
    }
    fprintf(stderr, "LIVE_WORKER_COPY %zu %zu %" PRIu64 "\\n", n, copied, delta_ns() - start);
}

// Populate only complete inherited windows.''')
replace('''static void prepare_worker_pages(GRef p, GRef c) {
    uint64_t start''', '''static void prepare_worker_pages(GRef p, GRef c) {
    if (getenv("GOOSE_NATIVE_WORKER_COPY")) {
        copy_worker_pages(p, c);
        return;
    }
    uint64_t start''')
args.output.write_text(s)
