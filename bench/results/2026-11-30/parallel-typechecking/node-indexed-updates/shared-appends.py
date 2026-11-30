#!/usr/bin/env python3
"""Publish populated append pages directly from the worker."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("source", type=Path)
cli.add_argument("output", type=Path)
args = cli.parse_args()
source = args.source.read_text()
here = Path(__file__).resolve().parent


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('    size_t mutations, appended;\n} SparseDiff;',
        '    size_t mutations, appended, shared_offset, shared_bytes;\n} SparseDiff;')
replace('    size_t bytes, dirty_pages, changed_rows, faults;',
        '    size_t bytes, dirty_pages, changed_rows, faults, shared_append_bytes, append_tail_bytes;')
mark = 'static void native_start(GRef p_ref, GRef c_ref) {'
replace(mark, (here / 'shared-appends.c').read_text() + '\n' + mark)
replace('    native_shared->launch = delta_ns();',
        '    native_shared->launch = delta_ns();\n    shared_appends_open();')
replace('    native_shared->protection_start = delta_ns();',
        '    native_shared->protection_start = delta_ns();\n    shared_appends_track();')
replace('''            if (array.len > before->array.len)
                sparse_copy(array.data + (size_t)before->array.len * width,
                            (size_t)(array.len - before->array.len) * width);''',
        '''            if (array.len > before->array.len) {
                const uint8_t *extra = array.data + (size_t)before->array.len * width;
                size_t bytes = (size_t)(array.len - before->array.len) * width;
                if (!shared_append_publish(i, extra, bytes, diff)) sparse_copy(extra, bytes);
            }''')
replace('    SPARSE_REQUIRE(n==1 && ready==1);\n}\nstatic void native_close(void) {',
        '    SPARSE_REQUIRE(n==1 && ready==1);\n    shared_appends_accept();\n}\n'
        'static void native_close(void) {\n    shared_appends_close();')
replace('''    if (packet->worker_len > first) {
        size_t bytes = (size_t)(packet->worker_len - first) * (size_t)packet->width;
        SPARSE_REQUIRE(bytes <= native_shared->bytes - packet->appended);
    }
    return (LiveAppends){native_shared->data + packet->appended, first, packet->worker_len,
                         packet->width};''',
        '''    const uint8_t *payload = native_shared->data + packet->appended;
    size_t bytes = (size_t)(packet->worker_len - first) * (size_t)packet->width;
    if (packet->shared_bytes) {
        SPARSE_REQUIRE(append_parent_view && bytes == packet->shared_bytes &&
                       packet->shared_offset <= append_file_size() &&
                       bytes <= append_file_size() - packet->shared_offset);
        payload = append_parent_view + packet->shared_offset;
    } else {
        SPARSE_REQUIRE(bytes <= native_shared->bytes - packet->appended);
    }
    return (LiveAppends){payload, first, packet->worker_len, packet->width};''')
replace('static void report_packet(void) {',
        '''static void report_packet(void) {
    if (append_table_count)
        fprintf(stderr, "LIVE_SHARED_APPEND %zu %zu\\n", native_shared->shared_append_bytes,
                native_shared->append_tail_bytes);''')
replace('''    SPARSE_REQUIRE(log == end);
    for (int64_t i = prefix; i < d->worker_len; i++, log += width) {''',
        '''    SPARSE_REQUIRE(log == end);
    log = live_appends(table).data;
    for (int64_t i = prefix; i < d->worker_len; i++, log += width) {''')
args.output.write_text(source)
