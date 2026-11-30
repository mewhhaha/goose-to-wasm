/* Scratch exchange of results from completed checks in the predecessor. */
#include <semaphore.h>

enum { PEER_MAX = 4096, PEER_SLOTS = 128, PEER_AUDIT_MAX = 256 * 1024 };
enum { PEER_TRACE, PEER_WAIT, PEER_READY };

typedef struct {
    int64_t reason, count;
    int64_t words[PEER_MAX];
} PeerPacket;

typedef struct {
    sem_t ready;
    int64_t producer, worker, applied, reject[3];
    uint64_t producer_start, published, requested, received;
    PeerPacket result;
} PeerSlot;

typedef struct {
    int mode, audit;
    int64_t future, predecessor, node_limit, type_limit, symbol_limit;
    size_t count;
    int64_t tokens[PEER_SLOTS];
    PeerSlot slots[PEER_SLOTS];
    PeerPacket early, ordered;
    size_t audit_lengths[3];
    unsigned char audit_logs[3][PEER_AUDIT_MAX];
} PeerExchange;

static PeerExchange *peer_exchange;

static void peer_create(int64_t future, int64_t predecessor, int64_t nodes,
                        int64_t types, int64_t symbols) {
    const char *value = getenv("GOOSE_LEASE_EXCHANGE");
    if (!value) return;
    const char *list = strchr(value, ':');
    if (!list) abort();
    ptrdiff_t len = list - value;
    int mode = len == 5 && !memcmp(value, "trace", 5) ? PEER_TRACE :
               len == 6 && !memcmp(value, "replay", 6) ? PEER_WAIT :
               len == 5 && !memcmp(value, "ready", 5) ? PEER_READY : -1;
    if (mode < 0) abort();
    PeerExchange *peer = mmap(NULL, sizeof *peer, PROT_READ | PROT_WRITE,
                              MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (peer == MAP_FAILED) abort();
    peer_exchange = peer;
    peer->mode = mode;
    peer->audit = getenv("GOOSE_LEASE_AUDIT") != NULL;
    peer->future = future;
    peer->predecessor = predecessor;
    peer->node_limit = nodes;
    peer->type_limit = types;
    peer->symbol_limit = symbols;
    for (;;) {
        char *end;
        int64_t token = strtoll(list + 1, &end, 10);
        size_t i = peer->count++;
        if (end == list + 1 || token < 0 || i >= PEER_SLOTS ||
            (i && peer->tokens[i-1] >= token)) abort();
        peer->tokens[i] = token;
        PeerSlot *slot = &peer->slots[i];
        slot->applied = -1;
        slot->producer = -1;
        slot->worker = -1;
        if (sem_init(&slot->ready, 1, 0) != 0) abort();
        if (!*end) break;
        if (*end != ',') abort();
        list = end;
    }
}

static PeerSlot *peer_slot(int64_t route) {
    if (!peer_exchange || route <= 0 || route > (int64_t)peer_exchange->count) abort();
    return &peer_exchange->slots[route - 1];
}

int64_t gt_peer_enter(int64_t token, int64_t target) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return 0;
    if (target == peer->future) return delta_child ? 3 : 4;
    if (target == peer->predecessor && !delta_child) return 5;
    size_t left = 0, right = peer->count;
    while (left < right) {
        size_t middle = left + (right - left) / 2;
        if (peer->tokens[middle] < token) left = middle + 1;
        else right = middle;
    }
    if (left == peer->count || peer->tokens[left] != token) return 0;
    PeerSlot *slot = &peer->slots[left];
    if (delta_child) {
        if (slot->requested) return 0;
        slot->worker = target;
        slot->requested = delta_ns();
        return peer->mode != PEER_TRACE && target < peer->node_limit ? -(int64_t)(left + 1) : 0;
    }
    if (slot->published || slot->producer_start) return 0;
    slot->producer = target;
    slot->producer_start = delta_ns();
    return (int64_t)(left + 6);
}

int64_t gt_peer_limit(void) { return peer_exchange->symbol_limit; }
int64_t gt_peer_node_limit(void) { return peer_exchange->node_limit; }
int64_t gt_peer_type_limit(void) { return peer_exchange->type_limit; }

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

void gt_peer_send(int64_t route, GForeignSlice values, int64_t reason) {
    PeerSlot *slot = peer_slot(route);
    if (delta_child || slot->published) abort();
    peer_copy(&slot->result, values, reason);
    slot->published = delta_ns();
    if (sem_post(&slot->ready) != 0) abort();
}

void gt_peer_compare(GForeignSlice values, int64_t reason) {
    if (!peer_exchange) abort();
    peer_copy(delta_child ? &peer_exchange->early : &peer_exchange->ordered, values, reason);
}

int64_t gt_peer_recv(int64_t route, GForeignSlice output) {
    PeerSlot *slot = peer_slot(route);
    if (!delta_child) abort();
    int status;
    if (peer_exchange->mode == PEER_READY) {
        do { status = sem_trywait(&slot->ready); } while (status < 0 && errno == EINTR);
    } else {
        struct timespec until;
        if (clock_gettime(CLOCK_REALTIME, &until) != 0) abort();
        until.tv_sec += 1;
        do { status = sem_timedwait(&slot->ready, &until); } while (status < 0 && errno == EINTR);
    }
    slot->received = delta_ns();
    if (status < 0 || slot->result.reason != 0 || output.len < slot->result.count) return 0;
    int64_t len = slot->result.count;
    if (len) memcpy(output.data, slot->result.words, (size_t)len * sizeof(int64_t));
    return len;
}

void gt_peer_applied(int64_t route, int64_t count) { peer_slot(route)->applied = count; }

void gt_peer_reject(int64_t route, int64_t reason, int64_t actual, int64_t expected) {
    PeerSlot *slot = peer_slot(route);
    slot->reject[0] = reason;
    slot->reject[1] = actual;
    slot->reject[2] = expected;
}

uint8_t gt_peer_audit(void) { return peer_exchange && peer_exchange->audit; }

void gt_peer_audit_write(int64_t role, GForeignSlice values) {
    if (!peer_exchange || !peer_exchange->audit || role < 3 || role > 5 ||
        values.len < 0 || values.len > PEER_AUDIT_MAX) abort();
    size_t at = (size_t)(role - 3);
    memcpy(peer_exchange->audit_logs[at], values.data, (size_t)values.len);
    peer_exchange->audit_lengths[at] = (size_t)values.len;
}

static void peer_producer_complete(void) {
    if (!peer_exchange) return;
    for (size_t i = 0; i < peer_exchange->count; i++) {
        if (!peer_exchange->slots[i].published)
            gt_peer_send((int64_t)i + 1, (GForeignSlice){NULL, 0}, 6);
    }
}

static void peer_print_packet(const char *name, const PeerPacket *packet) {
    fprintf(stderr, "PEER_%s %" PRId64, name, packet->reason);
    for (int64_t i = 0; i < packet->count; i++) fprintf(stderr, " %" PRId64, packet->words[i]);
    putc('\n', stderr);
}

static void peer_complete(void) {
    PeerExchange *peer = peer_exchange;
    if (!peer) return;
    fprintf(stderr, "PEER_LIMITS %" PRId64 " %" PRId64 " %" PRId64 "\n",
            peer->node_limit, peer->type_limit, peer->symbol_limit);
    for (size_t i = 0; i < peer->count; i++) {
        PeerSlot *s = &peer->slots[i];
        fprintf(stderr, "PEER_SLOT %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRId64
                " %" PRId64 " %" PRId64 " %" PRId64 "\n", peer->tokens[i],
                s->producer, s->worker, s->result.reason, s->producer_start, s->published,
                s->requested, s->received, s->applied, s->reject[0], s->reject[1], s->reject[2]);
        if (s->result.count <= 16) peer_print_packet("DEPENDENCY", &s->result);
        sem_destroy(&s->ready);
    }
    peer_print_packet("EARLY", &peer->early);
    peer_print_packet("ORDERED", &peer->ordered);
    if (peer->audit)
        for (size_t i = 0; i < 3; i++)
            fwrite(peer->audit_logs[i], 1, peer->audit_lengths[i], stderr);
    munmap(peer, sizeof *peer);
    peer_exchange = NULL;
}
