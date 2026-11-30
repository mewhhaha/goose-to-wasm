#!/usr/bin/env python3
"""Protect unused copies with lightweight Linux guard pages."""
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


replace('static size_t replica_part_count, replica_next;', '''static size_t replica_part_count, replica_next;
static bool replica_early_guard, replica_kernel_guard, replica_guard_failed;

static bool guard_replica_range(void *address, size_t bytes) {
#ifdef MADV_GUARD_INSTALL
    return madvise(address, bytes, MADV_GUARD_INSTALL) == 0;
#else
    (void)address;
    (void)bytes;
    return false;
#endif
}''')
replace('''        for (size_t first = part->first; first < part->end;) {
            if (!r->keep[first]) { ++first; continue; }
            size_t end = first + 1;
            while (end < part->end && r->keep[end]) ++end;
            size_t offset = first * native_page;
            memcpy(r->image + offset, (const void *)(r->original + offset), (end - first) * native_page);
            first = end;
        }''', '''        for (size_t first = part->first; first < part->end;) {
            bool keep = r->keep[first];
            size_t end = first + 1;
            while (end < part->end && r->keep[end] == keep) ++end;
            size_t offset = first * native_page, bytes = (end - first) * native_page;
            if (keep) memcpy(r->image + offset, (const void *)(r->original + offset), bytes);
            else if (replica_early_guard && !guard_replica_range(r->image + offset, bytes))
                __atomic_store_n(&replica_guard_failed, true, __ATOMIC_RELAXED);
            first = end;
        }''')
replace('''    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    replica_next = replica_part_count = 0;''', '''    if (!read_replica_plan(path)) { drop_worker_replicas(); return false; }
    const char *guard = getenv("GOOSE_NATIVE_REPLICA_GUARDS");
    replica_kernel_guard = guard && guard_replica_range(NULL, 0);
    replica_early_guard = replica_kernel_guard && !strcmp(guard, "early");
    replica_guard_failed = false;
    replica_next = replica_part_count = 0;''')
replace('''static void protect_worker_holes(void) {
    for (size_t table''', '''static void protect_worker_holes(void) {
    uint64_t start = delta_ns();
    size_t kernel = 0, protect = 0;
    if (replica_early_guard && !replica_guard_failed) {
        fputs("LIVE_REPLICA_GUARD early 0 0 0\\n", stderr);
        return;
    }
    for (size_t table''')
replace('''            SPARSE_REQUIRE(mprotect((void *)(r->original + first * native_page),
                                    (end - first) * native_page, PROT_NONE) == 0);
            first = end;
        }
    }
}''', '''            void *address = (void *)(r->original + first * native_page);
            size_t bytes = (end - first) * native_page;
            if (replica_kernel_guard && guard_replica_range(address, bytes)) ++kernel;
            else {
                SPARSE_REQUIRE(mprotect(address, bytes, PROT_NONE) == 0);
                ++protect;
            }
            first = end;
        }
    }
    fprintf(stderr, "LIVE_REPLICA_GUARD late %zu %zu %" PRIu64 "\\n", kernel, protect, delta_ns() - start);
}''')
args.output.write_text(source)
