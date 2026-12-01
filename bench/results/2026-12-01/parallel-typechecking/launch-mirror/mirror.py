#!/usr/bin/env python3
"""Use the dual-worker launch image as the reference for prefix changes."""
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


replace("    uint32_t *pages;\n} SparseBefore;", """    uint32_t *pages;
    const uint8_t **mirror;
} SparseBefore;""")
replace("static void native_track(void) {", """static int launch_mirror_fd = -1;
static size_t launch_mirror_pages;
static void bind_launch_mirror(SparseBefore *table);
static void end_launch_mirror_tracking(void);

static void native_track(void) {""")
replace("""        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, access) == 0);
    }
}""", """        SPARSE_REQUIRE(t->pages && mprotect((void *)t->first, t->limit - t->first, access) == 0);
        bind_launch_mirror(t);
    }
    end_launch_mirror_tracking();
}""")
replace("""static void sparse_row(const SparseBefore *t, const uint8_t *row, uint8_t *before) {""",
        """static const uint8_t *sparse_original_page(const SparseBefore *t, size_t index) {
    if (t->mirror && t->mirror[index]) return t->mirror[index];
    uint32_t saved = t->pages[index];
    return saved ? sparse_saved + (size_t)(saved - 1) * native_page : NULL;
}

static void sparse_row(const SparseBefore *t, const uint8_t *row, uint8_t *before) {""")
replace("""        uint32_t saved = t->pages[(page - t->first) / native_page];
        if (saved)
            memcpy(before + done, sparse_saved + (size_t)(saved - 1) * native_page + (at - page), bytes);""",
        """        const uint8_t *original = sparse_original_page(t, (page - t->first) / native_page);
        if (original) memcpy(before + done, original + (at - page), bytes);""")
replace("""    for (uintptr_t page = before->first; page < before->limit; page += native_page) {
        uint32_t saved = before->pages[(page - before->first) / native_page];
        if (!saved) continue;
        const uint8_t *saved_page = sparse_saved + (size_t)(saved - 1) * native_page;""",
        """    for (uintptr_t page = before->first; page < before->limit; page += native_page) {
        size_t index = (page - before->first) / native_page;
        const uint8_t *saved_page = sparse_original_page(before, index);
        if (!saved_page) continue;
        if (before->mirror && before->mirror[index] &&
            memcmp(saved_page, (const void *)page, native_page) == 0) continue;""")
replace("""    const uint8_t *keep;
    bool hidden, populated, installed;
} InheritedHole;""",
        """    const uint8_t *keep;
    size_t mirror_offset;
    bool hidden, populated, installed;
} InheritedHole;""")
replace("static int64_t hybrid_jobs;",
        "static int64_t hybrid_jobs;\n\n" + Path(__file__).with_name("windows.c").read_text())
replace("""    inherited_hole_count = 0;
}

static void drop_worker_replicas""",
        """    inherited_hole_count = 0;
    if (launch_mirror_fd >= 0) {
        SPARSE_REQUIRE(close(launch_mirror_fd) == 0);
        launch_mirror_fd = -1;
    }
}

static void drop_worker_replicas""")
replace("""    if (!inherited_hole_count) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {""",
        """    if (!inherited_hole_count) return false;
    const bool mirror = dual_snapshot && !hybrid_worker &&
                        !getenv("GOOSE_NATIVE_WORKER_ACCESS_PROBE") &&
                        getenv("GOOSE_NATIVE_LAUNCH_MIRROR");
    if (mirror && !open_launch_mirror()) return false;
    for (size_t i = 0; i < inherited_hole_count; ++i) {""")
replace("""            int sharing = dual_snapshot ? MAP_PRIVATE : MAP_SHARED;
            void *image = mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                               sharing | MAP_ANONYMOUS, -1, 0);""",
        """            int sharing = dual_snapshot ? MAP_PRIVATE : MAP_SHARED;
            void *image = mirror ?
                mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                     MAP_SHARED, launch_mirror_fd, (off_t)h->mirror_offset) :
                mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                     sharing | MAP_ANONYMOUS, -1, 0);""")
replace("""    if (!hybrid_worker) copy_hybrid_windows(jobs);
    fprintf(stderr, "LIVE_INHERIT_HOLES""",
        """    if (!hybrid_worker) copy_hybrid_windows(jobs);
    if (mirror) {
        for (size_t i = 0; i < inherited_hole_count; ++i) {
            const InheritedHole *h = &inherited_holes[i];
            if (h->image && mprotect(h->image, h->bytes, PROT_READ) != 0) return false;
        }
    }
    fprintf(stderr, "LIVE_INHERIT_HOLES""")
replace("""            void *mapped = h->image ?
                mremap(h->image, h->bytes, h->bytes, MREMAP_MAYMOVE | MREMAP_FIXED, h->address) :""",
        """            void *mapped;
            if (launch_mirror_fd >= 0 && h->image)
                mapped = mmap(h->address, h->bytes, PROT_READ | PROT_WRITE,
                              MAP_FIXED_NOREPLACE | MAP_PRIVATE,
                              launch_mirror_fd, (off_t)h->mirror_offset);
            else mapped = h->image ?
                mremap(h->image, h->bytes, h->bytes, MREMAP_MAYMOVE | MREMAP_FIXED, h->address) :""")
args.output.write_text(source)
