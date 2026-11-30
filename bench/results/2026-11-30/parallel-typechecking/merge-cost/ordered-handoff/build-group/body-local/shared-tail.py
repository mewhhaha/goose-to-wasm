#!/usr/bin/env python3
"""Give a canonical body lease independent backing for its newly allocated table rows."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


tables = (
    "T_P_nodes", "T_P_symbols", "T_C_scopes", "T_C_root_nodes",
    "T_C_effects", "T_C_effect_lists", "T_C_syntax_nodes",
    "T_C_node_nonnegative", "T_C_return_root_lists", "T_C_integer_work",
)
ids = dict(re.findall(r"^#define (T_[CP]_\w+) (\d+)$", source, re.M))
layout = "\n".join(f"    {ids[table]}, /* {table} */" for table in tables)
replace(
    "uint64_t high_water, ranges, inherited_bytes;",
    "uint64_t high_water, ranges, inherited_bytes, shared_tail;",
)
replace(
    "    uint64_t clear_ns, check_ns, pack_ns;",
    "    uint64_t clear_ns, check_ns, pack_ns, shared_bytes;",
)
replace(
    "static void delta_append(const void *source, size_t size) {",
    """// A body can push rows into its own file-backed tail. The live prefix is
// inherited normally. A boundary page stays private and uses row records.
enum { DELTA_TAIL_WINDOW = 16 * 1024 * 1024 };
static const size_t delta_tail_tables[] = {
""" + layout + """
};
typedef struct { size_t offset, first, capacity; } BodyTail;
static BodyTail delta_tails[DELTA_TABLES];
static int delta_tail_fd = -1;

static void close_delta_tails(void) {
    if (delta_tail_fd >= 0) close(delta_tail_fd);
    delta_tail_fd = -1;
}

static void plan_delta_tails(void) {
    memset(delta_tails, 0, sizeof delta_tails);
    if (!getenv("GOOSE_DELTA_SHARE_TAILS")) return;
    delta_tail_fd = memfd_create("goose-build-body", MFD_CLOEXEC);
    if (delta_tail_fd < 0) return;
    const size_t file_bytes = DELTA_COUNT(delta_tail_tables) * (size_t)DELTA_TAIL_WINDOW;
    if (ftruncate(delta_tail_fd, (off_t)file_bytes) != 0) {
        close_delta_tails();
        return;
    }
    for (size_t slot = 0; slot < DELTA_COUNT(delta_tail_tables); ++slot) {
        size_t table = delta_tail_tables[slot];
        const DeltaBefore *old = &delta_before[table];
        GArray a = old->array;
        if (!a.len || old->table.width <= 0 ||
            a.data != a.region->base || (uintptr_t)a.data % delta_page)
            continue;
        size_t bytes = (size_t)a.len * (size_t)old->table.width;
        size_t first = (bytes + delta_page - 1) & ~(delta_page - 1);
        if (first >= a.region->usable) continue;
        size_t capacity = a.region->usable - first;
        if (capacity > DELTA_TAIL_WINDOW) capacity = DELTA_TAIL_WINDOW;
        capacity &= ~(delta_page - 1);
        delta_tails[table] = (BodyTail){slot * (size_t)DELTA_TAIL_WINDOW, first, capacity};
    }
}

static void map_worker_delta_tails(void) {
    if (delta_tail_fd < 0) return;
    for (size_t table = 0; table < DELTA_TABLES; ++table) {
        BodyTail *tail = &delta_tails[table];
        if (!tail->capacity) continue;
        void *address = delta_before[table].array.data + tail->first;
        void *mapped = mmap(address, tail->capacity, PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_FIXED, delta_tail_fd, (off_t)tail->offset);
        if (mapped != address) _exit(8);
    }
}

static void delta_append(const void *source, size_t size) {""",
)
replace(
    """            delta_shared->live_bytes += bytes;
            if (old->array.len""",
    """            delta_shared->live_bytes += bytes;
            const BodyTail *tail = &delta_tails[i];
            if (delta_tail_fd >= 0 && current.data == old->array.data &&
                table.width == old->table.width && tail->capacity &&
                bytes > tail->first && bytes - tail->first <= tail->capacity) {
                table.shared_tail = bytes - tail->first;
                delta_shared->shared_bytes += table.shared_tail;
                bytes = tail->first;
            }
            if (old->array.len""",
)
replace(
    """        if (delta_profile_tables && delta_shared->data_bytes != written)
            fprintf(stderr, "LIVE_LOCAL_DELTA_TABLE %zu %" PRId64 " %" PRId64
                    " %" PRIu64 " %" PRIu64 " %d\\n", i, old->array.len, current.len,
                    delta_shared->data_bytes - written, table.inherited_bytes,
                    current.data != old->array.data);""",
    """        if (delta_profile_tables && (delta_shared->data_bytes != written || table.shared_tail))
            fprintf(stderr, "LIVE_LOCAL_DELTA_TABLE %zu %" PRId64 " %" PRId64
                    " %" PRIu64 " %" PRIu64 " %d %" PRIu64 "\\n", i, old->array.len, current.len,
                    delta_shared->data_bytes - written, table.inherited_bytes,
                    current.data != old->array.data, table.shared_tail);""",
)
replace(
    """        GRegion *region = old->array.region;
        if (apply && table.mapped""",
    """        const BodyTail *tail = &delta_tails[i];
        if (table.shared_tail &&
            (delta_tail_fd < 0 || !tail->capacity || table.inherited_bytes ||
             table.width != old->table.width ||
             table.base_offset != old->table.base_offset || bytes <= tail->first ||
             table.shared_tail != bytes - tail->first || table.shared_tail > tail->capacity))
            return 0;
        size_t packed_bytes = bytes - (size_t)table.shared_tail;
        GRegion *region = old->array.region;
        if (apply && table.mapped""",
)
replace(
    """            if (range.offset < previous || range.offset > bytes || range.size > bytes - range.offset)""",
    """            if (range.offset < previous || range.offset > packed_bytes ||
                range.size > packed_bytes - range.offset)""",
)
replace(
    """        if (apply) {
            GArray array = {data, table.count, region};""",
    """        if (apply) {
            if (table.shared_tail) {
                size_t length = ((size_t)table.shared_tail + delta_page - 1) & ~(delta_page - 1);
                void *address = data + tail->first;
                void *view = mmap(address, length, PROT_READ | PROT_WRITE,
                                  MAP_PRIVATE | MAP_FIXED, delta_tail_fd, (off_t)tail->offset);
                if (view != address) {
                    // Materialize the same tail if a dedicated mapping fails.
                    void *reserve = mmap(address, length, PROT_READ | PROT_WRITE,
                                         MAP_PRIVATE | MAP_FIXED | MAP_ANONYMOUS, -1, 0);
                    if (reserve != address ||
                        !delta_pread(delta_tail_fd, address, (size_t)table.shared_tail,
                                     (off_t)tail->offset)) abort();
                }
            }
            GArray array = {data, table.count, region};""",
)
replace(
    """    *delta_shared = (DeltaHeader){0};
    pid_t pid = fork();
    if (pid < 0) return 0;""",
    """    *delta_shared = (DeltaHeader){0};
    plan_delta_tails();
    pid_t pid = fork();
    if (pid < 0) {
        close_delta_tails();
        return 0;
    }""",
)
replace(
    """        delta_child = 1;
        uint64_t began = delta_ns();
        delta_clear""",
    """        delta_child = 1;
        uint64_t began = delta_ns();
        map_worker_delta_tails();
        delta_clear""",
)
replace(
    """        fprintf(stderr, "DELTA_FALLBACK %" PRId64 " %" PRId64 " %d\\n", node, target, got < 0 ? -1 : status);
        return 0;""",
    """        fprintf(stderr, "DELTA_FALLBACK %" PRId64 " %" PRId64 " %d\\n", node, target, got < 0 ? -1 : status);
        close_delta_tails();
        return 0;""",
)
replace(
    """    if (!delta_apply(p, c, 1)) abort();
    uint64_t finish = delta_ns();""",
    """    if (!delta_apply(p, c, 1)) abort();
    close_delta_tails();
    uint64_t finish = delta_ns();
    if (delta_shared->shared_bytes)
        fprintf(stderr, "LIVE_LOCAL_SHARED_BYTES %" PRIu64 "\\n", delta_shared->shared_bytes);""",
)
args.output.write_text(source)
