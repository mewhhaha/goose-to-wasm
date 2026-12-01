#!/usr/bin/env python3
"""Skip reading equal file-backed pages in a private worker view."""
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


replace("static void pack_worker_table(", """static uint64_t *launch_mirror_pagemap(const SparseBefore *table) {
    if (!table->mirror || !getenv("GOOSE_NATIVE_LAUNCH_MIRROR_PAGES")) return NULL;
    int fd = open("/proc/self/pagemap", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return NULL;
    size_t count = (table->limit - table->first) / native_page;
    uint64_t *flags = malloc(count * sizeof *flags);
    bool read = flags && delta_pread(fd, flags, count * sizeof *flags,
                                  (off_t)(table->first / native_page * sizeof *flags));
    close(fd);
    if (read) return flags;
    free(flags);
    return NULL;
}

static bool launch_mirror_file_page(uint64_t entry) {
    /* A private write replaces the original file page with an anonymous
       page. Unmapped and swapped entries take the byte comparison path. */
    const uint64_t file_page = UINT64_C(1) << 61;
    const uint64_t present = UINT64_C(1) << 63;
    return (entry & (file_page | present)) == (file_page | present);
}

static void pack_worker_table(""")
replace("""    size_t width = (size_t)diff->width;
    for (uintptr_t page = before->first; page < before->limit; page += native_page) {""",
        """    size_t width = (size_t)diff->width;
    uint64_t *page_flags = launch_mirror_pagemap(before);
    const bool validate_flags = page_flags && getenv("GOOSE_NATIVE_LAUNCH_MIRROR_VALIDATE_PAGES");
    size_t file_pages = 0;
    for (uintptr_t page = before->first; page < before->limit; page += native_page) {""")
replace("""        if (before->mirror && before->mirror[index] &&
            memcmp(saved_page, (const void *)page, native_page) == 0) continue;""",
        """        if (before->mirror && before->mirror[index]) {
            if (page_flags && launch_mirror_file_page(page_flags[index])) {
                if (validate_flags) SPARSE_REQUIRE(memcmp(saved_page, (const void *)page, native_page) == 0);
                ++file_pages;
                continue;
            }
            if (memcmp(saved_page, (const void *)page, native_page) == 0) continue;
        }""")
replace("""        next = last;
    }
    if (policy == SPARSE_ROWS) {""",
        """        next = last;
    }
    if (page_flags) {
        fprintf(stderr, "LIVE_LAUNCH_MIRROR_FILE_PAGES %zu %zu\\n", i, file_pages);
        free(page_flags);
    }
    if (policy == SPARSE_ROWS) {""")
args.output.write_text(source)
