#!/usr/bin/env python3
"""Copy the parsed arenas in the forked worker while the coordinator checks."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('    uint64_t split_worker_at;', '''    uint64_t split_worker_at, private_worker_ns;
    size_t private_worker_moves;''')
replace('static size_t private_prefix_count, private_prefix_bytes;',
        'static size_t private_prefix_count, private_prefix_bytes, private_copy_grain;')
replace('    SPARSE_REQUIRE(inventory || nodes_only || !strcmp(mode, "mutable"));',
        '''    bool worker_copy = !strcmp(mode, "async");
    bool chunk_copy = !strcmp(mode, "chunk");
    SPARSE_REQUIRE(inventory || nodes_only || worker_copy || chunk_copy || !strcmp(mode, "mutable"));
    if (worker_copy) private_copy_grain = SIZE_MAX;
    if (chunk_copy) private_copy_grain = (size_t)2 << 20;''')
replace('''        unsigned char *copy = mmap(NULL, length, PROT_READ | PROT_WRITE,
                                   MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED);
        memcpy(copy, array.data, length);
        SPARSE_REQUIRE(madvise(array.data, length, MADV_DONTFORK) == 0);''',
        '''        unsigned char *copy = NULL;
        if (!private_copy_grain) {
            copy = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            SPARSE_REQUIRE(copy != MAP_FAILED);
            memcpy(copy, array.data, length);
            SPARSE_REQUIRE(madvise(array.data, length, MADV_DONTFORK) == 0);
        }''')
marker = 'static void private_parsed_after_fork(bool worker) {'
replace(marker, '''static void private_copy_in_worker(void) {
    uint64_t start = delta_ns();
    size_t moves = 0;
    for (size_t i = 0; i < private_prefix_count; i++) {
        const PrivatePrefix item = private_prefix[i];
        unsigned char *copy = mmap(NULL, item.length, PROT_READ | PROT_WRITE,
                                   MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        SPARSE_REQUIRE(copy != MAP_FAILED);
        for (size_t first = 0; first < item.length;) {
            size_t bytes = item.length - first;
            if (bytes > private_copy_grain) bytes = private_copy_grain;
            unsigned char *dest = item.base + first;
            memcpy(copy + first, dest, bytes);
            // Replacing the old pages releases this process's snapshot as it advances.
            SPARSE_REQUIRE(mremap(copy + first, bytes, bytes, MREMAP_MAYMOVE | MREMAP_FIXED,
                                  dest) == dest);
            first += bytes;
            moves++;
        }
    }
    native_shared->private_worker_ns = delta_ns() - start;
    native_shared->private_worker_moves = moves;
}

''' + marker + '''
    if (private_copy_grain) {
        if (worker) private_copy_in_worker();
        return;
    }''')
replace('static void private_parsed_report(void) {',
        '''static void private_parsed_report(void) {
    if (private_copy_grain) {
        fprintf(stderr, "NATIVE_PRIVATE_WORKER %" PRIu64 " %zu\\n",
                native_shared->private_worker_ns, native_shared->private_worker_moves);
    }''')
args.output.write_text(source)
