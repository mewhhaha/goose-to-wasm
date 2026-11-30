#!/usr/bin/env python3
"""Replace only parent-written huge-page windows in the worker snapshot."""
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
    """typedef struct {
    uint8_t *keep, *image;
    uintptr_t original;""",
    """typedef struct {
    uint8_t *keep, *image, *written;
    uintptr_t original;""",
)
replace(
    "typedef struct { void *address; size_t bytes; } InheritedHole;",
    """typedef struct {
    void *address;
    size_t bytes;
    uint8_t *image;
    const uint8_t *keep;
    bool hidden;
} InheritedHole;""",
)
replace(
    "static bool inherit_sparse;",
    "static bool inherit_sparse, hybrid_sparse;",
)
replace(
    """        SPARSE_REQUIRE(madvise(h->address, h->bytes, MADV_DOFORK) == 0);""",
    """        if (h->hidden) SPARSE_REQUIRE(madvise(h->address, h->bytes, MADV_DOFORK) == 0);
        if (h->image) SPARSE_REQUIRE(munmap(h->image, h->bytes) == 0);""",
)
replace(
    "        free(r->keep);\n        *r = (SparseReplica){0};",
    "        free(r->keep);\n        free(r->written);\n        *r = (SparseReplica){0};",
)
replace(
    "    inherit_sparse = false;\n}\n\nstatic bool read_replica_plan",
    "    inherit_sparse = hybrid_sparse = false;\n}\n\nstatic bool read_replica_plan",
)
replace(
    "            if (!current->keep) { valid = false; break; }",
    """            if (hybrid_sparse) current->written = calloc(pages, 1);
            if (!current->keep || (hybrid_sparse && !current->written)) {
                valid = false;
                break;
            }""",
)
replace(
    "            memset(current->keep + a, 1, b - a);\n        } else",
    """            memset(current->keep + a, 1, b - a);
        } else if (kind == 'W' && hybrid_sparse && current && a < b && b <= current->pages) {
            memset(current->written + a, 1, b - a);
        } else""",
)
replace(
    "static bool stage_inherited_holes(const char *path) {",
    """static size_t hybrid_next;
static void *copy_hybrid_spans(void *unused) {
    (void)unused;
    for (;;) {
        size_t index = __atomic_fetch_add(&hybrid_next, 1, __ATOMIC_RELAXED);
        if (index >= inherited_hole_count) return NULL;
        const InheritedHole *h = &inherited_holes[index];
        if (!h->image) continue;
        size_t pages = h->bytes / native_page;
        for (size_t first = 0; first < pages;) {
            if (!h->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < pages && h->keep[end]) ++end;
            memcpy(h->image + first * native_page,
                   (const uint8_t *)h->address + first * native_page,
                   (end - first) * native_page);
            first = end;
        }
    }
}

static bool stage_hybrid_windows(int64_t jobs, uint64_t start) {
    const size_t huge = 2 * 1024 * 1024;
    size_t pages = 0, copied = 0;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        SparseReplica *r = &worker_replica[table];
        if (!r->written) continue;
        size_t table_start = inherited_hole_count;
        for (size_t first = 0; first < r->pages;) {
            uintptr_t address = r->original + first * native_page;
            size_t extent = (huge - (address & (huge - 1))) / native_page;
            if (extent > r->pages - first) extent = r->pages - first;
            SPARSE_REQUIRE(extent);
            if (memchr(r->written + first, 1, extent)) {
                r->hidden = true;
                pages += extent;
                for (size_t i = first; i < first + extent; ++i) copied += r->keep[i];
                InheritedHole *tail = inherited_hole_count > table_start ?
                                      &inherited_holes[inherited_hole_count - 1] : NULL;
                if (tail && (uintptr_t)tail->address + tail->bytes == address)
                    tail->bytes += extent * native_page;
                else {
                    if (inherited_hole_count == sizeof inherited_holes / sizeof *inherited_holes)
                        return false;
                    inherited_holes[inherited_hole_count++] = (InheritedHole){
                        .address = (void *)address, .bytes = extent * native_page, .keep = r->keep + first,
                    };
                }
            } else {
                memset(r->keep + first, 1, extent);
            }
            first += extent;
        }
    }
    if (!inherited_hole_count) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {
        InheritedHole *h = &inherited_holes[i];
        if (memchr(h->keep, 1, h->bytes / native_page)) {
            void *image = mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                               MAP_SHARED | MAP_ANONYMOUS, -1, 0);
            if (image == MAP_FAILED) return false;
            h->image = image;
        }
        if (madvise(h->address, h->bytes, MADV_DONTFORK) != 0) return false;
        h->hidden = true;
    }
    hybrid_next = 0;
    pthread_t workers[replica_jobs - 1];
    size_t started = 0;
    while (started < replica_jobs - 1 && (int64_t)started + 1 < jobs &&
           started + 1 < inherited_hole_count &&
           pthread_create(&workers[started], NULL, copy_hybrid_spans, NULL) == 0)
        ++started;
    copy_hybrid_spans(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
    fprintf(stderr, "LIVE_INHERIT_HOLES %zu %zu %" PRIu64 "\\n",
            inherited_hole_count, pages, delta_ns() - start);
    fprintf(stderr, "LIVE_HYBRID_COPIED %zu\\n", copied);
    return true;
}

static bool stage_inherited_holes(const char *path, int64_t jobs) {""",
)
replace(
    """    inherit_sparse = true;
    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    size_t pages = 0;""",
    """    inherit_sparse = true;
    hybrid_sparse = getenv("GOOSE_NATIVE_WORKER_HYBRID") != NULL;
    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    replica_kernel_guard = replica_early_guard = false;
    replica_guard_failed = false;
    if (hybrid_sparse) {
        if (stage_hybrid_windows(jobs, start)) return true;
        drop_worker_replicas();
        return false;
    }
    size_t pages = 0;""",
)
replace(
    "            inherited_holes[inherited_hole_count++] = (InheritedHole){address, bytes};",
    "            inherited_holes[inherited_hole_count++] = (InheritedHole){\n"
    "                .address = address, .bytes = bytes, .hidden = true,\n"
    "            };",
)
replace(
    """            void *mapped = mmap(h->address, h->bytes, PROT_NONE,
                                MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (mapped != h->address) _exit(96);""",
    """            void *mapped = h->image ?
                mremap(h->image, h->bytes, h->bytes, MREMAP_MAYMOVE | MREMAP_FIXED, h->address) :
                mmap(h->address, h->bytes, PROT_NONE,
                     MAP_FIXED_NOREPLACE | MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (mapped != h->address) _exit(96);""",
)
replace(
    "    bool sparse = inherit_plan ? stage_inherited_holes(inherit_plan) :",
    "    bool sparse = inherit_plan ? stage_inherited_holes(inherit_plan, ((DeltaProgram *)g_address(p))->P_jobs) :",
)
args.output.write_text(source)
