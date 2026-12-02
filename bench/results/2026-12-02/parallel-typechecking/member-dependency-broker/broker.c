/* This observer imports completed inherited declarations into the private
   worker. The ordered checker still owns all code and specialization rows. */
static const struct { int64_t function, token; } member_gate_target[] = {
    {201747, 360949}, {246078, 434116}, {279897, 489722}, {288397, 503716},
    {259098, 455014}, {259119, 455055}, {288471, 503835}, {288229, 503433},
    {288321, 503586}, {283123, 495107}, {287779, 502706}, {287840, 502812},
    {299287, 521406}, {260159, 456883}, {281485, 492476}, {279486, 489035},
};
enum { MEMBER_GATE_COUNT = sizeof member_gate_target / sizeof *member_gate_target };

typedef struct {
    sem_t published[MEMBER_GATE_COUNT];
    PeerExchange transport;
    pid_t coordinator;
    unsigned wait_ms;
    bool capture_only, partial, early;
    uint64_t partial_hash;
} MemberBroker;

static MemberBroker *member_broker;

static int member_gate_index(int64_t fn) {
    for (size_t i = 0; i < member_broker->transport.count; ++i)
        if (fn == member_gate_target[i].function) return (int)i;
    return -1;
}

static void member_gate_line(const char *event, int64_t fn, uint64_t elapsed,
                             int64_t a, int64_t b, int64_t d) {
    char line[256];
    int n = snprintf(line, sizeof line,
                     "LIVE_MEMBER_GATE %s %" PRId64 " %" PRIu64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                     event, fn, elapsed, a, b, d);
    SPARSE_REQUIRE(n > 0 && (size_t)n < sizeof line);
    ssize_t sent;
    do { sent = write(STDERR_FILENO, line, (size_t)n); } while (sent < 0 && errno == EINTR);
    SPARSE_REQUIRE(sent == n);
}

typedef struct {
    PeerExchange *exchange;
    int child;
    bool sibling;
} MemberTransport;

static MemberTransport member_transport_enter(bool worker) {
    MemberTransport state = {peer_exchange, delta_child, sibling_peer};
    SPARSE_REQUIRE(member_broker && !member_route_active);
    peer_exchange = &member_broker->transport;
    delta_child = worker;
    sibling_peer = false;
    member_route_active = true;
    return state;
}

static void member_transport_leave(MemberTransport state) {
    member_route_active = false;
    sibling_peer = state.sibling;
    delta_child = state.child;
    peer_exchange = state.exchange;
}

static void member_gate_publish(int slot, int64_t base, GRef p, GRef c, int64_t fn,
                                int64_t diagnostics, int64_t warnings, bool partial) {
    PeerSlot *packet = &member_broker->transport.slots[slot];
    if (packet->published) return;
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uint8_t *node = owner_row(nodes, fn, 64);
    if (!partial && !(cell64(node, 8) & 256)) return;
    MemberTransport saved = member_transport_enter(false);
    member_partial_receipt = partial;
    packet->producer = fn;
    effect_receipt_publish(base, p, c, fn, diagnostics, warnings, slot + 1);
    member_partial_receipt = false;
    member_transport_leave(saved);
    member_gate_line(partial ? "partial-publish" : "publish", fn, packet->published,
                     packet->result.reason, packet->result.count,
                     owner_table(p, c, T_C_specializations).len);
    SPARSE_REQUIRE(sem_post(&member_broker->published[slot]) == 0);
}

static bool member_broker_start(int64_t base, GRef p, GRef c) {
    const char *request = combined_first_getenv("GOOSE_MEMBER_BROKER");
    if (!request) return true;
    if (member_broker) return false;
    const bool capture = !strcmp(request, "trace");
    char *end = NULL;
    const unsigned long wait = capture ? 0 : strtoul(request, &end, 10);
    if (!capture && (end == request || *end || wait > 150)) return false;
    const char *limit = combined_first_getenv("GOOSE_MEMBER_BROKER_LIMIT");
    const unsigned long count = limit ? strtoul(limit, &end, 10) : 4;
    if ((limit && (end == limit || *end)) || !count || count > MEMBER_GATE_COUNT) return false;
    const bool partial = combined_first_getenv("GOOSE_MEMBER_BROKER_ACTIVE") != NULL;
    if (partial && (first_member_cut != 229338 || count != MEMBER_GATE_COUNT)) return false;
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    for (size_t i = 0; i < count; ++i) {
        int64_t fn = member_gate_target[i].function;
        if (fn >= nodes.len || cell32(owner_row(nodes, fn, 64), 20) != member_gate_target[i].token)
            return false;
    }
    MemberBroker *map = mmap(NULL, sizeof *map, PROT_READ | PROT_WRITE,
                             MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (map == MAP_FAILED) return false;
    member_broker = map;
    map->coordinator = getpid();
    map->wait_ms = (unsigned)wait;
    map->capture_only = capture;
    map->partial = partial;
    map->early = partial && combined_first_getenv("GOOSE_MEMBER_BROKER_EARLY_ACTIVE") != NULL;
    map->transport.node_limit = nodes.len;
    map->transport.type_limit = owner_table(p, c, T_P_types).len;
    map->transport.symbol_limit = owner_table(p, c, T_P_symbols).len;
    map->transport.mode = PEER_READY;
    map->transport.count = count;
    const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
    const int64_t warnings = owner_table(p, c, T_P_warnings).len;
    for (size_t i = 0; i < count; ++i) {
        PeerSlot *slot = &map->transport.slots[i];
        slot->producer = slot->worker = slot->applied = -1;
        map->transport.tokens[i] = member_gate_target[i].token;
        SPARSE_REQUIRE(sem_init(&map->published[i], 1, 0) == 0);
        SPARSE_REQUIRE(sem_init(&slot->ready, 1, 0) == 0);
        member_gate_publish((int)i, base, p, c, member_gate_target[i].function, diagnostics, warnings, false);
    }
    member_gate_line("start", -1, 0, map->transport.node_limit,
                     map->transport.type_limit, map->transport.symbol_limit);
    return true;
}

static int member_gate_wait(int slot, unsigned ms) {
    int result;
    if (ms == 0) {
        do { result = sem_trywait(&member_broker->published[slot]); } while (result < 0 && errno == EINTR);
    } else {
        struct timespec until;
        SPARSE_REQUIRE(clock_gettime(CLOCK_MONOTONIC, &until) == 0);
        until.tv_nsec += (long)ms * 1000000;
        if (until.tv_nsec >= 1000000000) { until.tv_nsec -= 1000000000; ++until.tv_sec; }
        do { result = sem_clockwait(&member_broker->published[slot], CLOCK_MONOTONIC, &until); }
        while (result < 0 && errno == EINTR);
    }
    return result;
}

static bool member_in_frame(GRef p, GRef c, int64_t fn) {
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const OwnerRows frames = owner_table(p, c, T_C_need_frames);
    for (int64_t at = checker->C_need_path; at >= 0;) {
        const uint8_t *frame = owner_row(frames, at, 16);
        if (cell64(frame, 0) == fn) return true;
        at = cell64(frame, 8);
    }
    return false;
}

static void member_call_context(GRef p, GRef c, int64_t fn) {
    const int64_t dependency = 299287; /* expression */
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const bool active = member_in_frame(p, c, dependency);
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const int64_t checked = (cell64(owner_row(nodes, dependency, 64), 8) & 256) != 0;
    member_gate_line("ordered-context", fn, delta_ns(), checker->C_function_node, active, checked);
}

static uint64_t member_prefix_hash(GRef p, GRef c, int64_t fn) {
    const int links[] = {T_C_effect_lists, T_C_return_root_lists};
    const int rows[] = {T_C_effects, T_C_return_roots};
    uint64_t hash = UINT64_C(1469598103934665603);
    for (size_t i = 0; i < sizeof links / sizeof *links; ++i) {
        const OwnerRows head = owner_table(p, c, links[i]);
        const OwnerRows values = owner_table(p, c, rows[i]);
        for (int64_t at = frontier_list_head(head, fn); at >= 0;) {
            const uint8_t *row = owner_row(values, at, values.width);
            for (int64_t b = 0; b < values.width - 8; ++b)
                hash = (hash ^ row[b]) * UINT64_C(1099511628211);
            at = cell64(row, values.width - 8);
        }
        hash = (hash ^ (uint64_t)links[i]) * UINT64_C(1099511628211);
    }
    return hash;
}

static void member_capture_backedge(int slot, int64_t base, GRef p, GRef c, int64_t fn) {
    const int64_t caller = ((const DeltaChecker *)g_address(c))->C_function_node;
    const bool early = member_broker->early && caller == 299363;
    if ((!early && !member_in_frame(p, c, 294074)) || !member_in_frame(p, c, fn)) return;
    const uint64_t hash = member_prefix_hash(p, c, fn);
    if ((early || caller == 265466) && !member_broker->transport.slots[slot].published) {
        member_broker->partial_hash = hash;
        member_gate_publish(slot, base, p, c, fn, owner_table(p, c, T_P_diagnostics).len,
                            owner_table(p, c, T_P_warnings).len, true);
    }
    member_gate_line("backedge-prefix", fn, delta_ns(), caller, hash == member_broker->partial_hash,
                     owner_table(p, c, T_C_effects).len);
}

static bool member_gate_begin(MemberGateFrame *frame, int64_t base, GRef p, GRef c, int64_t fn) {
    if (!member_broker || fn < 0) return false;
    const int slot = member_gate_index(fn);
    const bool context = fn == 294074 || fn == 244625 || fn == 286275 || fn == 299287;
    if ((slot < 0 && !context) || first_member_child == (getpid() == member_broker->coordinator)) return false;
    if (context && !first_member_child && combined_first_getenv("GOOSE_MEMBER_BROKER_CONTEXT"))
        member_call_context(p, c, fn);
    if (slot < 0) return false;
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uint8_t *node = owner_row(nodes, fn, 64);
    if (cell32(node, 20) != member_gate_target[slot].token || cell64(node, 8) & 256) return false;
    if (!first_member_child) {
        if (member_broker->partial && fn == 299287) member_capture_backedge(slot, base, p, c, fn);
        *frame = (MemberGateFrame){.slot = slot + 1, .base = base, .fn = fn, .p = p, .c = c,
            .diagnostics = owner_table(p, c, T_P_diagnostics).len,
            .warnings = owner_table(p, c, T_P_warnings).len};
        return false;
    }

    const int64_t caller = ((const DeltaChecker *)g_address(c))->C_function_node;
    if (member_broker->partial && fn == 299287 && (caller != 265466 || !member_in_frame(p, c, 294074)))
        return false;
    PeerSlot *packet = &member_broker->transport.slots[slot];
    if (packet->worker >= 0) return false;
    packet->worker = fn;
    const int64_t frames = owner_table(p, c, T_C_need_frames).len;
    const int64_t specs = owner_table(p, c, T_C_specializations).len;
    uint64_t start = delta_ns();
    member_gate_line("request", fn, start, caller, frames, specs);
    if (member_broker->capture_only) return false;
    if (member_gate_wait(slot, member_broker->wait_ms)) {
        member_gate_line("late", fn, delta_ns() - start, caller, frames, specs);
        return false;
    }
    MemberTransport saved = member_transport_enter(true);
    const int64_t prepared_type = cell32(node, 48);
    const bool stable_signature = prepared_type >= 0 && prepared_type < member_broker->transport.type_limit &&
        packet->result.count >= EFFECT_RECEIPT_HEADER && packet->result.words[7] == prepared_type &&
        packet->result.words[4] >= 0 && packet->result.words[4] < member_broker->transport.type_limit;
    const bool reused = stable_signature && effect_receipt_install(base, p, c, fn, slot + 1);
    member_transport_leave(saved);
    if (!reused) {
        member_gate_line("reject", fn, delta_ns() - start, packet->result.reason,
                         packet->reject[0], packet->reject[1]);
        return false;
    }
    SPARSE_REQUIRE(((const DeltaChecker *)g_address(c))->C_function_node == caller &&
                   owner_table(p, c, T_C_need_frames).len == frames &&
                   owner_table(p, c, T_C_specializations).len == specs);
    member_gate_line("resume", fn, delta_ns() - start, caller, frames, specs);
    return true;
}

static void member_gate_finish(MemberGateFrame *frame) {
    if (!frame->slot) return;
    member_gate_publish(frame->slot - 1, frame->base, frame->p, frame->c, frame->fn,
                        frame->diagnostics, frame->warnings, false);
}

static void member_broker_close(void) {
    if (!member_broker) return;
    for (size_t i = 0; i < member_broker->transport.count; ++i) {
        SPARSE_REQUIRE(sem_destroy(&member_broker->published[i]) == 0);
        SPARSE_REQUIRE(sem_destroy(&member_broker->transport.slots[i].ready) == 0);
    }
    SPARSE_REQUIRE(munmap(member_broker, sizeof *member_broker) == 0);
    member_broker = NULL;
}
