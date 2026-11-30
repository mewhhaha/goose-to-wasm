#!/usr/bin/env python3
"""Build worker-only checker mappings from actual page access cohorts."""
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


replace('static void sparse_fault(int signal_number, siginfo_t *info, void *context) {', '''typedef struct {
    uint8_t *keep, *image;
    uintptr_t original;
    size_t pages;
    bool hidden;
} SparseReplica;

static SparseReplica worker_replica[DELTA_TABLES];

static void sparse_fault(int signal_number, siginfo_t *info, void *context) {''')
replace('''        size_t index = (page - table->first) / native_page;
        if (worker_access_probe) {''', '''        size_t index = (page - table->first) / native_page;
        const SparseReplica *replica = &worker_replica[i];
        if (replica->hidden && index < replica->pages && !replica->keep[index])
            _exit(96);
        if (worker_access_probe) {''')
replace('static bool worker_pages_enabled;', '''static bool worker_pages_enabled;

static size_t replica_bytes(const SparseReplica *r) {
    return r->pages * native_page;
}

static void drop_worker_replicas(void) {
    for (size_t t = 0; t < DELTA_TABLES; ++t) {
        SparseReplica *r = &worker_replica[t];
        if (r->hidden) SPARSE_REQUIRE(madvise((void *)r->original, replica_bytes(r), MADV_DOFORK) == 0);
        if (r->image) SPARSE_REQUIRE(munmap(r->image, replica_bytes(r)) == 0);
        free(r->keep);
        *r = (SparseReplica){0};
    }
}

static bool read_replica_plan(const char *path) {
    FILE *input = fopen(path, "r");
    if (!input) return false;
    SparseReplica *current = NULL;
    char kind;
    size_t a, b;
    bool valid = true;
    int fields;
    while ((fields = fscanf(input, " %c %zu %zu", &kind, &a, &b)) == 3) {
        if (kind == 'T') {
            if (a >= DELTA_TABLES || worker_replica[a].keep) { valid = false; break; }
            const SparseBefore *meta = &sparse_before[a];
            const GArray *array = &meta->array;
            uintptr_t original = (uintptr_t)array->data;
            if (!array->region || meta->watch <= 0 || meta->width <= 0 ||
                array->data != array->region->base || array->data != array->region->entry ||
                original % native_page) { valid = false; break; }
            size_t bytes = (size_t)meta->watch * (size_t)meta->width;
            size_t pages = (bytes + native_page - 1) / native_page;
            if (b != pages || pages * native_page > array->region->usable) { valid = false; break; }
            current = &worker_replica[a];
            *current = (SparseReplica){.keep = calloc(pages, 1), .original = original, .pages = pages};
            if (!current->keep) { valid = false; break; }
        } else if (kind == 'R' && current && a < b && b <= current->pages) {
            // Native write tracking reads a full group when its first page is written.
            a &= ~(native_granule - 1);
            b = (b + native_granule - 1) & ~(native_granule - 1);
            if (b > current->pages) b = current->pages;
            memset(current->keep + a, 1, b - a);
        } else { valid = false; break; }
    }
    if (fields != EOF || ferror(input)) valid = false;
    fclose(input);
    return valid && current;
}

// A group of read-only copies can be prepared from the same ordered state.
typedef struct { SparseReplica *table; size_t first, end; } ReplicaPart;

enum { replica_jobs = 8, replica_max_parts = DELTA_TABLES * 4 };
static ReplicaPart replica_parts[replica_max_parts];
static size_t replica_part_count, replica_next;

static void *copy_replica_parts(void *argument) {
    (void)argument;
    for (;;) {
        size_t index = __atomic_fetch_add(&replica_next, 1, __ATOMIC_RELAXED);
        if (index >= replica_part_count) return NULL;
        const ReplicaPart *part = &replica_parts[index];
        SparseReplica *r = part->table;
        for (size_t first = part->first; first < part->end;) {
            if (!r->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < part->end && r->keep[end]) ++end;
            size_t offset = first * native_page;
            memcpy(r->image + offset, (const void *)(r->original + offset), (end - first) * native_page);
            first = end;
        }
    }
}

static bool stage_worker_replicas(const char *path, int64_t jobs) {
    uint64_t start = delta_ns();
    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    replica_next = replica_part_count = 0;
    size_t tables = 0, original_pages = 0, copied_pages = 0;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        SparseReplica *r = &worker_replica[table];
        if (!r->keep) continue;
        r->image = mmap(NULL, replica_bytes(r), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (r->image == MAP_FAILED) { r->image = NULL; drop_worker_replicas(); return false; }
        size_t parts = r->pages >= 1024 ? 4 : 1;
        for (size_t part = 0; part < parts; ++part)
            replica_parts[replica_part_count++] = (ReplicaPart){r, r->pages * part / parts,
                                                               r->pages * (part + 1) / parts};
        ++tables;
        original_pages += r->pages;
        for (size_t page = 0; page < r->pages; ++page) copied_pages += r->keep[page];
    }
    pthread_t workers[replica_jobs - 1];
    size_t started = 0;
    while (started < replica_jobs - 1 && (int64_t)started + 1 < jobs &&
           started + 1 < replica_part_count &&
           pthread_create(&workers[started], NULL, copy_replica_parts, NULL) == 0)
        ++started;
    copy_replica_parts(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
    for (size_t t = 0; t < DELTA_TABLES; ++t) {
        SparseReplica *r = &worker_replica[t];
        if (!r->keep) continue;
        if (madvise((void *)r->original, replica_bytes(r), MADV_DONTFORK) != 0) {
            drop_worker_replicas();
            return false;
        }
        r->hidden = true;
    }
    fprintf(stderr, "LIVE_SPARSE_STAGED %zu %zu %zu %" PRIu64 "\\n",
            tables, original_pages, copied_pages, delta_ns() - start);
    return true;
}

static void install_worker_replicas(void) {
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        SparseReplica *r = &worker_replica[table];
        if (!r->hidden) continue;
        size_t length = replica_bytes(r);
        void *target = (void *)r->original;
        SPARSE_REQUIRE(mremap(r->image, length, length, MREMAP_MAYMOVE | MREMAP_FIXED, target) == target);
        r->image = NULL;
    }
}

static void protect_worker_holes(void) {
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        const SparseReplica *r = &worker_replica[table];
        if (!r->hidden) continue;
        for (size_t first = 0; first < r->pages;) {
            if (r->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < r->pages && !r->keep[end]) ++end;
            SPARSE_REQUIRE(mprotect((void *)(r->original + first * native_page),
                                    (end - first) * native_page, PROT_NONE) == 0);
            first = end;
        }
    }
}''')
replace('''    bool isolated = worker_pages_enabled && getenv("GOOSE_NATIVE_WORKER_ISOLATE") &&''', '''    const char *replica_plan = worker_pages_enabled ? getenv("GOOSE_NATIVE_WORKER_SPARSE_PLAN") : NULL;
    bool sparse = replica_plan && stage_worker_replicas(replica_plan, ((DeltaProgram *)g_address(p))->P_jobs);
    bool isolated = !sparse && worker_pages_enabled && getenv("GOOSE_NATIVE_WORKER_ISOLATE") &&''')
replace('''        if (second_worker != 0) {
            if (isolated) finish_worker_isolation(true);''', '''        if (second_worker != 0) {
            if (sparse) drop_worker_replicas();
            if (isolated) finish_worker_isolation(true);''')
replace('''    if (isolated) finish_worker_isolation(false);
    else if (worker_pages_enabled) prepare_worker_pages(p, c);''', '''    if (sparse) install_worker_replicas();
    else if (isolated) finish_worker_isolation(false);
    else if (worker_pages_enabled) prepare_worker_pages(p, c);''')
replace('''        close(copied[1]);
    }
    native_track();''', '''        close(copied[1]);
    }
    native_track();
    if (sparse) protect_worker_holes();''')
args.output.write_text(source)
