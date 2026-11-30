static LookWork stream_work, *stream_result;
static OwnedEvent *stream_ordered_group;

static void *stream_mapping(size_t bytes) {
    void *p = mmap(NULL, bytes, PROT_READ | PROT_WRITE,
                   MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    SPARSE_REQUIRE(p != MAP_FAILED);
    return p;
}

static void stream_prepare(GRef p) {
    const char *option = getenv("GOOSE_NATIVE_CHECKPOINT_STREAM");
    if (!option) return;
    char extra;
    SPARSE_REQUIRE(sscanf(option, "%" SCNd64 ":%" SCNd64 "%c", &stream_demand, &stream_target, &extra) == 2);
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    SPARSE_REQUIRE(stream_target >= 0 && stream_target < look_len(program->f4) &&
                   stream_target != checkpoint_stop && stream_demand >= 0 &&
                   stream_demand != look_state.demand);
    g_t17 n = look_node((DeltaProgram *)program, stream_target);
    SPARSE_REQUIRE(n.f2 == 3 && (n.f1 & 384) == 0 && n.f8 >= 0);
    SPARSE_REQUIRE(checkpoint_stop >= 0 && native_shared && owned && owner_direct &&
                   !getenv("GOOSE_LEASE_EXCHANGE") && !getenv("GOOSE_OWNER_TRACE") &&
                   !getenv("GOOSE_NATIVE_CHECKPOINT_LOAD") && !getenv("GOOSE_NATIVE_CHECKPOINT_SAVE") &&
                   !getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") && !capture_node_anchors &&
                   !profile_body_frames);
    stream_owners = stream_mapping(sizeof *owned);
    stream_packet = stream_mapping(sizeof *native_shared);
    stream_result = stream_mapping(sizeof *stream_result);
    memcpy(stream_owners->base, owned->base, sizeof owned->base);
    SPARSE_REQUIRE(pipe(stream_owner_fd) == 0 && pipe(stream_packet_fd) == 0);
}

static void stream_detach(int side) {
    if (!stream_packet) return;
    int end = side == WORKER ? 0 : 1;
    SPARSE_REQUIRE(close(stream_owner_fd[end]) == 0 && close(stream_packet_fd[end]) == 0);
}

// Copy the live trace before sealing the immutable tape delivered to the join.
static void stream_snapshot(GRef p, GRef c, int side) {
    OwnedTape *to = &stream_owners->side[side], *from = &owned->side[side];
    to->count = from->count;
    to->depth = from->depth;
    if (from->count) memcpy(to->events, from->events, (size_t)from->count * sizeof *from->events);
    if (from->depth) memcpy(to->stack, from->stack, (size_t)from->depth * sizeof *from->stack);
    if (side == WORKER) {
        stream_owners->sites = owned->sites;
        if (owned->sites)
            memcpy(stream_owners->site, owned->site, owned->sites * sizeof *owned->site);
    } else {
        // The installed group's allocations already have canonical IDs. Its
        // parent must exclude them when matching its own allocations.
        SPARSE_REQUIRE(to->count < OWN_EVENTS);
        int32_t index = to->count++;
        stream_ordered_group = &to->events[index];
        *stream_ordered_group = (OwnedEvent){.category = -1, .function = checkpoint_stop,
                                             .first = -1, .last = -1, .next = -1};
        owner_lengths(p, c, stream_ordered_group->begin);
        if (to->depth) {
            OwnedEvent *parent = &to->events[to->stack[to->depth - 1]];
            if (parent->last >= 0) to->events[parent->last].next = index;
            else parent->first = index;
            parent->last = index;
        }
    }
}

static void stream_accept_first(GRef p, GRef c) {
    SPARSE_REQUIRE(stream_ordered_group != NULL);
    owner_lengths(p, c, stream_ordered_group->end);
    stream_ordered_group = NULL;
    for (int domain = 0; domain < O_COUNT; ++domain) {
        if (carry_domain(domain)) {
            stream_map[domain] = native_maps[domain];
            native_maps[domain].alias = NULL;
        }
    }
    look_print("EARLY", look_state.result);
    if (install_mode != 2) look_print("SERIAL", &look_state.serial);
    native_owner_close();
    SPARSE_REQUIRE(munmap(look_state.result, sizeof *look_state.result) == 0);
}

static void stream_next(int side) {
    if (side == WORKER) {
        stream_packet->launch = native_shared->launch;
        stream_packet->protection_start = native_shared->protection_start;
        stream_packet->work_start = native_shared->work_start;
        SPARSE_REQUIRE(munmap(native_shared, sizeof *native_shared) == 0);
        SPARSE_REQUIRE(munmap(owned, sizeof *owned) == 0);
        SPARSE_REQUIRE(munmap(look_state.result, sizeof *look_state.result) == 0);
    }
    owned = stream_owners;
    native_shared = stream_packet;
    look_state.result = stream_result;
    stream_owners = NULL;
    stream_packet = NULL;
    stream_result = NULL;
    memcpy(owned_fd, stream_owner_fd, sizeof owned_fd);
    memcpy(native_signals, stream_packet_fd, sizeof native_signals);
    owned_side = side;
    closed_owner_depth = 0;
    stream_stage = 1;
    checkpoint_stop = live_worker_root = look_state.callee = stream_target;
    checkpoint_entry = -1;
    look_state.demand = stream_demand;
}

static void stream_forget_map(void) {
    for (int domain = 0; domain < O_COUNT; ++domain) {
        free(stream_map[domain].alias);
        stream_map[domain].alias = NULL;
    }
}

static void stream_discard(void) {
    if (stream_packet) {
        close(stream_owner_fd[0]);
        close(stream_packet_fd[0]);
        munmap(stream_packet, sizeof *stream_packet);
        munmap(stream_owners, sizeof *stream_owners);
        munmap(stream_result, sizeof *stream_result);
        stream_packet = NULL;
    }
    stream_forget_map();
}

static void stream_reap(void) {
    if (look_state.pid > 0) {
        int status;
        pid_t got;
        do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
        look_state.pid = 0;
    }
}
