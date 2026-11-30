/* Single test dependency between an ordered and speculative checker. */
#include <semaphore.h>

enum { PEER_MAX = 4096, PEER_AUDIT_MAX = 256 * 1024 };
typedef struct {
    int64_t reason, count;
    int64_t words[PEER_MAX];
} PeerPacket;
typedef struct {
    sem_t ready;
    int64_t token, future, producer, symbol_limit;
    int replay, audit;
    uint64_t producer_start, worker_request, received_ns, published_ns;
    int64_t applied, reject_reason, reject_actual, reject_expected;
    PeerPacket dependency, early, ordered;
    size_t audit_lengths[3];
    unsigned char audit_logs[3][PEER_AUDIT_MAX];
} PeerExchange;

static PeerExchange *peer_exchange;

static void peer_create(int64_t target, int64_t producer, int64_t symbols) {
    const char *value = getenv("GOOSE_LEASE_EXCHANGE");
    if (!value) return;
    char mode[16];
    int64_t token;
    if (sscanf(value, "%15[^:]:%" SCNd64, mode, &token) != 2 || token < 0 ||
        (strcmp(mode, "trace") != 0 && strcmp(mode, "replay") != 0)) abort();
    void *memory = mmap(NULL, sizeof(PeerExchange), PROT_READ | PROT_WRITE,
                        MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (memory == MAP_FAILED) abort();
    peer_exchange = memory;
    peer_exchange->token = token;
    peer_exchange->future = target;
    peer_exchange->producer = producer;
    peer_exchange->audit = getenv("GOOSE_LEASE_AUDIT") != NULL;
    peer_exchange->symbol_limit = symbols;
    peer_exchange->replay = strcmp(mode, "replay") == 0;
    peer_exchange->applied = -1;
    if (sem_init(&peer_exchange->ready, 1, 0) != 0) abort();
}

int64_t gt_peer_enter(int64_t token, int64_t target) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return 0;
    if (target == peer->future) return delta_child ? 3 : 4;
    if (target == peer->producer && !delta_child) return 5;
    if (token != peer->token) return 0;
    if (delta_child) {
        if (peer->worker_request) return 0;
        peer->worker_request = delta_ns();
        return peer->replay ? 2 : 0;
    }
    if (peer->published_ns || peer->producer_start) return 0;
    peer->producer_start = delta_ns();
    return 1;
}

int64_t gt_peer_limit(void) {
    return peer_exchange ? peer_exchange->symbol_limit : 0;
}

static void peer_copy(PeerPacket *packet, GForeignSlice values, int64_t reason) {
    packet->reason = reason;
    if (values.len < 0 || values.len > PEER_MAX) {
        packet->reason = 9;
        packet->count = 0;
        return;
    }
    packet->count = values.len;
    if (packet->count) memcpy(packet->words, values.data, (size_t)packet->count * sizeof(int64_t));
}

void gt_peer_send(GForeignSlice values, int64_t reason) {
    PeerExchange *peer = peer_exchange;
    if (!peer || delta_child || peer->published_ns) abort();
    peer_copy(&peer->dependency, values, reason);
    peer->published_ns = delta_ns();
    if (sem_post(&peer->ready) != 0) abort();
}

void gt_peer_compare(GForeignSlice values, int64_t reason) {
    if (!peer_exchange) abort();
    PeerPacket *packet = delta_child ? &peer_exchange->early : &peer_exchange->ordered;
    peer_copy(packet, values, reason);
}

int64_t gt_peer_recv(GForeignSlice output) {
    PeerExchange *peer = peer_exchange;
    if (!peer || !delta_child) abort();
    struct timespec until;
    if (clock_gettime(CLOCK_REALTIME, &until) != 0) abort();
    until.tv_sec += 10;
    int status;
    do { status = sem_timedwait(&peer->ready, &until); } while (status < 0 && errno == EINTR);
    peer->received_ns = delta_ns();
    if (status < 0 || peer->dependency.reason != 0 ||
        output.len < peer->dependency.count) return 0;
    const int64_t len = peer->dependency.count;
    if (len) memcpy(output.data, peer->dependency.words, (size_t)len * sizeof(int64_t));
    return len;
}

void gt_peer_applied(int64_t count) {
    peer_exchange->applied = count;
}

void gt_peer_reject(int64_t reason, int64_t actual, int64_t expected) {
    peer_exchange->reject_reason = reason;
    peer_exchange->reject_actual = actual;
    peer_exchange->reject_expected = expected;
}

uint8_t gt_peer_audit(void) {
    return peer_exchange && peer_exchange->audit;
}

void gt_peer_audit_write(int64_t role, GForeignSlice values) {
    if (!peer_exchange || !peer_exchange->audit || role < 3 || role > 5 ||
        values.len < 0 || values.len > PEER_AUDIT_MAX) abort();
    size_t at = (size_t)(role - 3);
    memcpy(peer_exchange->audit_logs[at], values.data, (size_t)values.len);
    peer_exchange->audit_lengths[at] = (size_t)values.len;
}

static void peer_producer_complete(void) {
    if (peer_exchange && !peer_exchange->published_ns)
        gt_peer_send((GForeignSlice){NULL, 0}, 6);
}

static void peer_print_packet(const char *name, const PeerPacket *packet) {
    fprintf(stderr, "PEER_%s %" PRId64, name, packet->reason);
    for (int64_t i = 0; i < packet->count; i++) fprintf(stderr, " %" PRId64, packet->words[i]);
    putc('\n', stderr);
}

static void peer_complete(void) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return;
    fprintf(stderr, "PEER_TIMES %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRId64 "\n",
            peer->producer_start, peer->published_ns, peer->worker_request, peer->received_ns, peer->applied);
    fprintf(stderr, "PEER_REJECT %" PRId64 " %" PRId64 " %" PRId64 "\n",
            peer->reject_reason, peer->reject_actual, peer->reject_expected);
    peer_print_packet("DEPENDENCY", &peer->dependency);
    peer_print_packet("EARLY", &peer->early);
    peer_print_packet("ORDERED", &peer->ordered);
    if (peer->audit)
        for (size_t role = 0; role < 3; ++role)
            fwrite(peer->audit_logs[role], 1, peer->audit_lengths[role], stderr);
    sem_destroy(&peer->ready);
    munmap(peer, sizeof *peer);
    peer_exchange = NULL;
}
