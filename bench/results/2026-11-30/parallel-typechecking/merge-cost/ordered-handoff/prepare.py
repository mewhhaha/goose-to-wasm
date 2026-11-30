#!/usr/bin/env python3
"""Fault in the completed worker packet before the coordinator asks for it."""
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


replace('static void native_ready(void) {', r'''static pthread_t packet_prepare_thread;
static bool packet_prepare_started;
static const uint8_t *packet_prepared_appends;
static int packet_prepare_fd;

static size_t populate_read_pages(const void *start, size_t size) {
    if (!size) return 0;
    uintptr_t begin = (uintptr_t)start;
    uintptr_t first = begin & ~(uintptr_t)(native_page - 1);
    uintptr_t end = (begin + size + native_page - 1) & ~(uintptr_t)(native_page - 1);
    if (madvise((void *)first, end - first, MADV_POPULATE_READ) != 0) return 0;
    return (end - first) / native_page;
}

static void *prepare_packet_pages(void *unused) {
    (void)unused;
    struct pollfd ready = {packet_prepare_fd, POLLIN, 0};
    int status;
    do { status = poll(&ready, 1, -1); } while (status < 0 && errno == EINTR);
    close(packet_prepare_fd);
    if (status != 1 || !(ready.revents & POLLIN)) return NULL;

    uint64_t start = delta_ns();
    const SparseExchange *packet = native_shared;
    const size_t data_bytes = offsetof(SparseExchange, data) + packet->bytes;
    SPARSE_REQUIRE(packet->bytes <= sizeof packet->data);
    size_t packet_pages = populate_read_pages(packet, data_bytes);
    size_t append_pages = 0;
    if (packet->shared_append_bytes && append_fd >= 0) {
        size_t length = append_file_size();
        const uint8_t *view = mmap(NULL, length, PROT_READ, MAP_SHARED, append_fd, 0);
        if (view != MAP_FAILED) {
            for (size_t table = 0; table < DELTA_TABLES; ++table) {
                const SparseDiff *diff = &packet->tables[table];
                SPARSE_REQUIRE(diff->shared_offset <= length &&
                               diff->shared_bytes <= length - diff->shared_offset);
                append_pages += populate_read_pages(view + diff->shared_offset, diff->shared_bytes);
            }
            packet_prepared_appends = view;
        }
    }
    fprintf(stderr, "LIVE_PACKET_PREPARE %zu %zu %" PRIu64 "\n",
            packet_pages, append_pages, delta_ns() - start);
    return NULL;
}

static void join_packet_prepare(void) {
    if (!packet_prepare_started) return;
    uint64_t start = delta_ns();
    SPARSE_REQUIRE(pthread_join(packet_prepare_thread, NULL) == 0);
    packet_prepare_started = false;
    fprintf(stderr, "LIVE_PACKET_PREPARE_JOIN %" PRIu64 "\n", delta_ns() - start);
}

static void discard_packet_prepare(void) {
    join_packet_prepare();
    if (!packet_prepared_appends) return;
    SPARSE_REQUIRE(munmap((void *)packet_prepared_appends, append_file_size()) == 0);
    packet_prepared_appends = NULL;
}

static void begin_packet_prepare(void) {
    // These runs use an independent worker with no root transfer to wait for.
    if (!ordered_prelude_count || root_input || freeze_appends ||
        !getenv("GOOSE_NATIVE_PACKET_PREPARE")) return;
    packet_prepare_fd = dup(native_signals[0]);
    if (packet_prepare_fd < 0) return;
    packet_prepare_started = pthread_create(&packet_prepare_thread, NULL,
                                            prepare_packet_pages, NULL) == 0;
    if (packet_prepare_started) SPARSE_REQUIRE(atexit(discard_packet_prepare) == 0);
    else close(packet_prepare_fd);
}

static void native_ready(void) {
    join_packet_prepare();''')
replace('static pthread_t packet_prepare_thread;', '#include <poll.h>\n\nstatic pthread_t packet_prepare_thread;')
replace('''    SPARSE_REQUIRE(n==1 && ready==1);
    shared_appends_accept();''', '''    SPARSE_REQUIRE(n==1 && ready==1);
    if (packet_prepared_appends) {
        append_parent_view = packet_prepared_appends;
        packet_prepared_appends = NULL;
    } else shared_appends_accept();''')
replace('''        native_detach();
        if (prelude_only && !early_frontend && !worker_pages_enabled) {''', '''        native_detach();
        if (prelude_only) begin_packet_prepare();
        if (prelude_only && !early_frontend && !worker_pages_enabled) {''')
replace('''            stream_discard();
            if (native_shared) {''', '''            discard_packet_prepare();
            stream_discard();
            if (native_shared) {''')
args.output.write_text(source)
