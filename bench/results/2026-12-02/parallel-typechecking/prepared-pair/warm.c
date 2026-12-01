/* Each independent packet can populate the coordinator's read mappings as
 * soon as its worker closes the terminal tape. A separate pipe cancels waits
 * if an earlier worker is rejected before the second receives its roots. */
typedef struct {
    const SparseExchange *packet;
    const uint8_t *appends;
    size_t append_length;
    int append_file, ready, cancel[2];
    pthread_t thread;
    bool started;
} PairPacket;

static PairPacket pair_packets[2];

static void *pair_packet_warm(void *argument) {
    PairPacket *input = argument;
    struct pollfd waits[] = {{input->cancel[0], POLLIN, 0}, {input->ready, POLLIN, 0}};
    int status;
    do { status = poll(waits, 2, -1); } while (status < 0 && errno == EINTR);
    if (status <= 0 || waits[0].revents || !(waits[1].revents & POLLIN)) return NULL;
    const SparseExchange *packet = input->packet;
    if (packet->bytes > sizeof packet->data) return NULL;
    uint64_t start = delta_ns();
    size_t pages = 0, appends = 0;
    if (!packet->warm_count || packet->warm_count > PAIR_PACK_RUNS) return NULL;
    pages = populate_read_pages(packet, offsetof(SparseExchange, data));
    for (size_t i = 0; i < packet->warm_count; ++i) {
        size_t first = packet->warm_stride * i;
        size_t bytes = packet->warm_used[i];
        if (first > packet->bytes || bytes > packet->bytes - first) return NULL;
        pages += populate_read_pages(packet->data + first, bytes);
    }
    const size_t length = input->append_length;
    if (packet->shared_append_bytes && input->append_file >= 0) {
        const uint8_t *view = mmap(NULL, length, PROT_READ, MAP_SHARED, input->append_file, 0);
        if (view != MAP_FAILED) {
            for (size_t table = 0; table < DELTA_TABLES; table++) {
                const SparseDiff *diff = &packet->tables[table];
                if (diff->shared_offset > length || diff->shared_bytes > length - diff->shared_offset) {
                    SPARSE_REQUIRE(munmap((void *)view, length) == 0);
                    return NULL;
                }
                appends += populate_read_pages(view + diff->shared_offset, diff->shared_bytes);
            }
            input->appends = view;
        }
    }
    fprintf(stderr, "LIVE_PAIR_PACKET_WARM %td %zu %zu %" PRIu64 "\n",
            input - pair_packets, pages, appends, delta_ns() - start);
    return NULL;
}

static void pair_packet_join(PairPacket *input, bool cancel) {
    if (!input->started) return;
    uint64_t start = delta_ns();
    if (cancel) SPARSE_REQUIRE(close(input->cancel[1]) == 0);
    SPARSE_REQUIRE(pthread_join(input->thread, NULL) == 0);
    if (!cancel) SPARSE_REQUIRE(close(input->cancel[1]) == 0);
    SPARSE_REQUIRE(close(input->cancel[0]) == 0 && close(input->ready) == 0);
    if (input->append_file >= 0) SPARSE_REQUIRE(close(input->append_file) == 0);
    input->started = false;
    fprintf(stderr, "LIVE_PAIR_PACKET_JOIN %td %d %" PRIu64 "\n",
            input - pair_packets, cancel, delta_ns() - start);
}

static void pair_packet_discard(void) {
    for (size_t i = 0; i < 2; i++) {
        PairPacket *input = &pair_packets[i];
        pair_packet_join(input, true);
        if (!input->appends) continue;
        SPARSE_REQUIRE(munmap((void *)input->appends, input->append_length) == 0);
        input->appends = NULL;
    }
}

static void pair_packet_start(PairPacket *input, const SparseExchange *packet, int reader, int append) {
    if (pipe2(input->cancel, O_CLOEXEC) != 0) return;
    input->packet = packet;
    input->append_length = append_file_size();
    input->ready = dup(reader);
    input->append_file = append >= 0 ? dup(append) : -1;
    if (input->ready >= 0 && pthread_create(&input->thread, NULL, pair_packet_warm, input) == 0) {
        input->started = true;
        return;
    }
    if (input->ready >= 0) close(input->ready);
    if (input->append_file >= 0) close(input->append_file);
    close(input->cancel[0]);
    close(input->cancel[1]);
}

static void pair_packet_begin(void) {
    if (!independent_complete || !stream_packet ||
        prelude_only || three_checkpoints || !getenv("GOOSE_EARLY_PAIR_PACKET_WARM"))
        return;
    if (atexit(pair_packet_discard) != 0) return;
    pair_packet_start(&pair_packets[0], native_shared, native_signals[0], append_fd);
    pair_packet_start(&pair_packets[1], stream_packet, stream_packet_fd[0], second_append_fd);
}

static bool pair_packet_accept(void) {
    PairPacket *input = &pair_packets[stream_stage == 1];
    if (!input->appends) return false;
    append_parent_view = input->appends;
    input->appends = NULL;
    return true;
}
