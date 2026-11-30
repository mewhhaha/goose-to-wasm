#!/usr/bin/env python3
"""Omit unused checker pages from the worker while retaining the original parent mappings."""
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


replace(
    """static void drop_worker_replicas(void) {
    for (size_t t = 0; t < DELTA_TABLES; ++t) {""",
    """typedef struct { void *address; size_t bytes; } InheritedHole;
static InheritedHole inherited_holes[1024];
static size_t inherited_hole_count;
static bool inherit_sparse;

static void reset_inherited_holes(void) {
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        const InheritedHole *h = &inherited_holes[i];
        SPARSE_REQUIRE(madvise(h->address, h->bytes, MADV_DOFORK) == 0);
    }
    inherited_hole_count = 0;
}

static void drop_worker_replicas(void) {
    if (inherit_sparse) reset_inherited_holes();
    for (size_t t = 0; t < DELTA_TABLES; ++t) {""",
)
replace(
    "        if (r->hidden) SPARSE_REQUIRE(madvise((void *)r->original, replica_bytes(r), MADV_DOFORK) == 0);",
    "        if (r->hidden && !inherit_sparse)\n"
    "            SPARSE_REQUIRE(madvise((void *)r->original, replica_bytes(r), MADV_DOFORK) == 0);",
)
replace(
    """        *r = (SparseReplica){0};
    }
}

static bool read_replica_plan""",
    """        *r = (SparseReplica){0};
    }
    inherit_sparse = false;
}

static bool read_replica_plan""",
)
replace(
    "static bool stage_worker_replicas(const char *path, int64_t jobs) {",
    """static bool stage_inherited_holes(const char *path) {
    uint64_t start = delta_ns();
    inherit_sparse = true;
    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    size_t pages = 0;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        SparseReplica *r = &worker_replica[table];
        if (!r->keep) continue;
        for (size_t first = 0; first < r->pages;) {
            if (r->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < r->pages && !r->keep[end]) ++end;
            void *address = (void *)(r->original + first * native_page);
            size_t bytes = (end - first) * native_page;
            if (inherited_hole_count == sizeof inherited_holes / sizeof *inherited_holes ||
                madvise(address, bytes, MADV_DONTFORK) != 0) {
                drop_worker_replicas();
                return false;
            }
            inherited_holes[inherited_hole_count++] = (InheritedHole){address, bytes};
            r->hidden = true;
            pages += end - first;
            first = end;
        }
    }
    replica_kernel_guard = replica_early_guard = false;
    replica_guard_failed = false;
    fprintf(stderr, "LIVE_INHERIT_HOLES %zu %zu %" PRIu64 "\\n",
            inherited_hole_count, pages, delta_ns() - start);
    if (!inherited_hole_count) {
        drop_worker_replicas();
        return false;
    }
    return true;
}

static bool stage_worker_replicas(const char *path, int64_t jobs) {""",
)
replace(
    """static void install_worker_replicas(void) {
    for (size_t table""",
    """static void install_worker_replicas(void) {
    if (inherit_sparse) {
        for (size_t i = 0; i < inherited_hole_count; ++i) {
            const InheritedHole *h = &inherited_holes[i];
            void *mapped = mmap(h->address, h->bytes, PROT_NONE,
                                MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (mapped != h->address) _exit(96);
        }
        fputs("LIVE_INHERIT_GUARDED\\n", stderr);
        return;
    }
    for (size_t table""",
)
replace(
    """    const char *replica_plan = worker_pages_enabled ? getenv("GOOSE_NATIVE_WORKER_SPARSE_PLAN") : NULL;
    bool sparse = replica_plan && stage_worker_replicas(replica_plan, ((DeltaProgram *)g_address(p))->P_jobs);""",
    """    const char *replica_plan = worker_pages_enabled ? getenv("GOOSE_NATIVE_WORKER_SPARSE_PLAN") : NULL;
    const char *inherit_plan = worker_pages_enabled ? getenv("GOOSE_NATIVE_WORKER_INHERIT_PLAN") : NULL;
    bool sparse = inherit_plan ? stage_inherited_holes(inherit_plan) :
        replica_plan && stage_worker_replicas(replica_plan, ((DeltaProgram *)g_address(p))->P_jobs);""",
)
args.output.write_text(source)
