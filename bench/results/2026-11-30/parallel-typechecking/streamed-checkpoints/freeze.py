#!/usr/bin/env python3
"""Freeze published append pages and remap only their later modifications."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
s = args.source.read_text()


def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new, 1)


replace('    size_t mutations, appended, shared_offset, shared_bytes;',
        '''    size_t mutations, appended, shared_offset, shared_bytes;
    size_t patch_at, patch_pages;''')
replace('    size_t bytes, dirty_pages, changed_rows, faults, shared_append_bytes, append_tail_bytes;',
        '''    size_t bytes, dirty_pages, changed_rows, faults, shared_append_bytes, append_tail_bytes;
    size_t frozen_pages, append_patch_pages;''')
mark = 'static void shared_appends_open(void) {'
replace(mark, Path(__file__).with_name('freeze.c').read_text() + '\n' + mark)
replace('    SPARSE_REQUIRE(append_fd >= 0 && ftruncate(append_fd, (off_t)append_file_size()) == 0);',
        '''    freeze_appends = getenv("GOOSE_NATIVE_CHECKPOINT_FREEZE") != NULL;
    SPARSE_REQUIRE(!freeze_appends || getenv("GOOSE_NATIVE_CHECKPOINT_STREAM"));
    size_t file_bytes = append_file_size() * (freeze_appends ? 2 : 1);
    SPARSE_REQUIRE(append_fd >= 0 && ftruncate(append_fd, (off_t)file_bytes) == 0);''')
replace('    if (stream_target >= 0 && stream_stage == 0) return false;',
        '    if (stream_target >= 0 && stream_stage == 0 && !freeze_appends) return false;')
replace('''    for (size_t done = 0; done < tail;) {
        ssize_t n = pwrite(append_fd, source + done, tail - done, (off_t)(at + done));
        if (n < 0 && errno == EINTR) continue;
        SPARSE_REQUIRE(n > 0);
        done += (size_t)n;
    }
    diff->shared_offset = at;''',
        '''    if (freeze_appends && stream_stage == 1) {
        diff->patch_at = native_shared->bytes;
        if (tail) {
            size_t page = at & ~(native_page - 1);
            write_append_page(source, tail, append_file_size() + at);
            record_append_patch(diff, page);
        }
        publish_append_patches(table, diff);
    } else if (tail) write_append_page(source, tail, at);
    diff->shared_offset = at;''')
replace('''    SPARSE_REQUIRE(append_parent_view != MAP_FAILED);
}''',
        '''    SPARSE_REQUIRE(append_parent_view != MAP_FAILED);
    if (freeze_appends && stream_stage == 1) remap_append_patches();
}''')
replace('    if (!stream_packet) shared_appends_close();\n    munmap(native_shared, sizeof *native_shared);',
        '''    if (!stream_packet) {
        shared_appends_close();
    } else if (append_parent_view) {
        SPARSE_REQUIRE(munmap((void *)append_parent_view, append_file_size()) == 0);
        append_parent_view = NULL;
    }
    munmap(native_shared, sizeof *native_shared);''')
replace('    uintptr_t page = address & ~(native_page - 1);',
        '''    uintptr_t page = address & ~(native_page - 1);
    if (freeze_appends && frozen_append_fault(page)) return;''')
replace('''    native_finish(checkpoint_program, checkpoint_checker);
    if (stream_packet) stream_snapshot''',
        '''    native_finish(checkpoint_program, checkpoint_checker);
    if (stream_packet && freeze_appends) freeze_worker_appends();
    if (stream_packet) stream_snapshot''')
replace('''static void report_packet(void) {
    if (append_table_count)''',
        '''static void report_packet(void) {
    if (freeze_appends)
        fprintf(stderr, "LIVE_STREAM_FROZEN %d %zu %zu\\n", stream_stage,
                native_shared->frozen_pages, native_shared->append_patch_pages);
    if (append_table_count)''')
args.output.write_text(s)
