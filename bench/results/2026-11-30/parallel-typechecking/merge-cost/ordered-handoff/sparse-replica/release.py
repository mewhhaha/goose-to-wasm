#!/usr/bin/env python3
"""Transfer worker replicas without a second copy and retire consumed packets off the join."""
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


replace('''    size_t tables = 0, original_pages = 0, copied_pages = 0;
    for (size_t table''', '''    size_t tables = 0, original_pages = 0, copied_pages = 0;
    bool shared = getenv("GOOSE_NATIVE_SHARED_REPLICA") != NULL;
    int mapping = shared ? MAP_SHARED : MAP_PRIVATE;
    for (size_t table''')
replace('r->image = mmap(NULL, replica_bytes(r), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);',
        'r->image = mmap(NULL, replica_bytes(r), PROT_READ | PROT_WRITE, mapping | MAP_ANONYMOUS, -1, 0);')
replace('''    fprintf(stderr, "LIVE_SPARSE_STAGED %zu %zu %zu %" PRIu64''', '''    if (shared) fputs("LIVE_REPLICA_SHARED\\n", stderr);
    fprintf(stderr, "LIVE_SPARSE_STAGED %zu %zu %zu %" PRIu64''')
replace('static void native_close(void) {', '''typedef struct {
    SparseExchange *packet;
    const uint8_t *appends;
    size_t extent;
    int fd;
} ConsumedPacket;

static ConsumedPacket consumed_packet;
static pthread_t dispose_thread;
static bool dispose_started;

static void *dispose_consumed_packet(void *unused) {
    (void)unused;
    ConsumedPacket retired = consumed_packet;
    uint64_t start = delta_ns();
    if (retired.appends) SPARSE_REQUIRE(munmap((void *)retired.appends, retired.extent) == 0);
    if (retired.fd >= 0) SPARSE_REQUIRE(close(retired.fd) == 0);
    SPARSE_REQUIRE(munmap(retired.packet, sizeof *retired.packet) == 0);
    fprintf(stderr, "LIVE_PACKET_DISPOSE %" PRIu64 "\\n", delta_ns() - start);
    return NULL;
}

static void join_dispose_packet(void) {
    if (dispose_started) SPARSE_REQUIRE(pthread_join(dispose_thread, NULL) == 0);
    dispose_started = false;
}

static bool retire_consumed_packet(void) {
    if (!ordered_prelude_count || stream_packet || dispose_started || install_mode != 2 ||
        !getenv("GOOSE_NATIVE_ASYNC_PACKET_DISPOSE")) return false;
    consumed_packet = (ConsumedPacket){native_shared, append_parent_view, append_file_size(), append_fd};
    if (pthread_create(&dispose_thread, NULL, dispose_consumed_packet, NULL) != 0) return false;
    dispose_started = true;
    SPARSE_REQUIRE(atexit(join_dispose_packet) == 0);
    append_parent_view = NULL;
    append_fd = -1;
    append_table_count = 0;
    native_shared = NULL;
    return true;
}

static void native_close(void) {''')
replace('''            native_close();
            merge_part("close", -1, &segment);''', '''            if (!retire_consumed_packet()) native_close();
            merge_part("close", -1, &segment);''')
args.output.write_text(source)
