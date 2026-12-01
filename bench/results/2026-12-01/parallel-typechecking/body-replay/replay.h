/* A replay of one pinned checker subtree. Only row positions and cursor
   counts come from the footprint. Both row images and the event tape come
   from the live prepare worker. */
typedef struct {
    int table, width, index_domain;
    bool dense;
    int64_t sender_begin, sender_end, receiver_begin, receiver_end;
    size_t mutation_count;
    const int32_t *mutation_ids;
} ReplayTablePlan;

#include "footprint.h"

enum { REPLAY_EVENT_LIMIT = 1024, REPLAY_SITE_LIMIT = 2048,
       REPLAY_BYTE_LIMIT = 2 * 1024 * 1024 };
#define REPLAY_TABLES (sizeof replay_plan / sizeof *replay_plan)
typedef struct {
    int32_t root, first_child, last_child, event_count;
    size_t sites_at, site_count, clones_at, clone_count;
    int64_t need_path;
    bool valid;
    OwnedEvent events[REPLAY_EVENT_LIMIT];
    OwnedSite sites[REPLAY_SITE_LIMIT];
    uint32_t clones[REPLAY_EVENT_LIMIT];
    uint8_t bytes[REPLAY_BYTE_LIMIT];
} ReplayPacket;
static ReplayPacket *replay_packet;
static ReplayPacket *replay_staged;
static bool replay_install;

static size_t replay_append_bytes(const ReplayTablePlan *t, bool sender) {
    return (size_t)(sender ? t->sender_end - t->sender_begin :
                              t->receiver_end - t->receiver_begin) * (size_t)t->width;
}
static size_t replay_mutation_bytes(const ReplayTablePlan *t) {
    return t->mutation_count * (size_t)t->width;
}

static void replay_init(void) {
    const char *mode = getenv("GOOSE_NATIVE_REVERSE_REPLAY");
    if (!mode) return;
    SPARSE_REQUIRE(reverse_node_patch && (!strcmp(mode, "install") || !strcmp(mode, "stage")));
    replay_install = !strcmp(mode, "install");
    replay_packet = stream_mapping(sizeof *replay_packet);
    replay_staged = calloc(1, sizeof *replay_staged);
    SPARSE_REQUIRE(replay_staged);
}

static bool replay_sender_entry(GRef p, GRef c, const int64_t *at) {
    ReplayPacket *pack = replay_packet;
    if (memcmp(at, replay_sender_length, sizeof replay_sender_length)) return false;
    size_t cursor = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++) {
        const ReplayTablePlan *t = &replay_plan[i];
        OwnerRows table = owner_table(p, c, t->table);
        if (table.width != t->width || (t->sender_begin >= 0 && table.len != t->sender_begin))
            return false;
        size_t bytes = replay_mutation_bytes(t);
        if (cursor + 2 * bytes + replay_append_bytes(t, true) > REPLAY_BYTE_LIMIT)
            return false;
        for (size_t j = 0; j < t->mutation_count; j++) {
            int32_t row = t->mutation_ids[j];
            if (row >= table.len) return false;
            memcpy(pack->bytes + cursor + j * (size_t)t->width,
                   owner_row(table, row, t->width), (size_t)t->width);
        }
        cursor += 2 * bytes + replay_append_bytes(t, true);
    }
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const OwnedTape *tape = &owned->side[WORKER];
    pack->root = tape->count - 1;
    pack->sites_at = owned->sites;
    pack->clones_at = tape->expansion_count;
    pack->need_path = checker->C_need_path;
    return true;
}

static void replay_sender_leave(GRef p, GRef c, const OwnedEvent *event) {
    ReplayPacket *pack = replay_packet;
    if (!pack || !pack->valid) return;
    OwnedTape *tape = &owned->side[WORKER];
    SPARSE_REQUIRE(event == tape->events + pack->root);
    pack->event_count = tape->count - pack->root - 1;
    pack->site_count = owned->sites - pack->sites_at;
    pack->clone_count = tape->expansion_count - pack->clones_at;
    if (pack->event_count > REPLAY_EVENT_LIMIT || pack->site_count > REPLAY_SITE_LIMIT ||
        pack->clone_count > REPLAY_EVENT_LIMIT) {
        pack->valid = false;
        return;
    }
    pack->first_child = event->first;
    pack->last_child = event->last;
    memcpy(pack->events, event + 1, (size_t)pack->event_count * sizeof pack->events[0]);
    memcpy(pack->sites, owned->site + pack->sites_at, pack->site_count * sizeof pack->sites[0]);
    memcpy(pack->clones, tape->expansion_clones + pack->clones_at,
           pack->clone_count * sizeof pack->clones[0]);
    size_t cursor = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++) {
        const ReplayTablePlan *t = &replay_plan[i];
        OwnerRows table = owner_table(p, c, t->table);
        if (t->sender_end >= 0 && table.len != t->sender_end) {
            pack->valid = false;
            return;
        }
        size_t bytes = replay_mutation_bytes(t);
        for (size_t j = 0; j < t->mutation_count; j++)
            memcpy(pack->bytes + cursor + bytes + j * (size_t)t->width,
                   owner_row(table, t->mutation_ids[j], t->width), (size_t)t->width);
        cursor += 2 * bytes;
        if (t->sender_begin >= 0) {
            size_t appended = replay_append_bytes(t, true);
            memcpy(pack->bytes + cursor, owner_row(table, t->sender_begin, t->width), appended);
            cursor += appended;
        }
    }
}

static void replay_fields(int table, uint8_t *row, int64_t from_path, int64_t to_path) {
    if (table == T_C_scopes) {
        /* No local name identifiers are allocated by the pinned subtree.
           Its 4 short name hashes have the same token spelling and token IDs. */
        row_i64(row, 0, O_SCOPES); row_i64(row, 8, O_NODES);
        row_i64(row, 24, O_NODES); row_i64(row, 32, O_SCOPES);
        row_i64(row, 40, O_VARIABLES);
        for (size_t field = 62; field < 78; field += 4) row_i32(row, field, O_SYMBOLS);
    } else if (table == T_C_need_frames && cell64(row, 8) == from_path) {
        row_i64(row, 0, O_NODES);
        live_set_word(row, 8, to_path);
    } else if (table == T_C_integer_work) {
        /* In this footprint, every index-sized value in the new node
           interval is a node reference. Other values are preserved. */
        int64_t value = cell64(row, 0);
        const ReverseRelocation *map = &reverse_relocation;
        if (value >= map->from[O_NODES] && value < map->end[O_NODES])
            row_i64(row, 0, O_NODES);
        row_i64(row, 8, O_INTEGER);
    } else {
        state_relocate(table, row);
    }
}

static bool replay_stage_tables(GRef p, GRef c, int64_t need_path, unsigned *external) {
    const ReplayPacket *pack = replay_packet;
    size_t in = 0, out = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++) {
        const ReplayTablePlan *t = &replay_plan[i];
        OwnerRows table = owner_table(p, c, t->table);
        if (table.width != t->width || (t->receiver_begin >= 0 && table.len != t->receiver_begin))
            return false;
        size_t bytes = replay_mutation_bytes(t);
        for (size_t j = 0; j < t->mutation_count; j++) {
            int32_t row = t->mutation_ids[j];
            size_t at = j * (size_t)t->width;
            if (row >= table.len || memcmp(owner_row(table, row, t->width),
                                           pack->bytes + in + at, (size_t)t->width)) {
                fprintf(stderr, "LIVE_REPLAY_ROW_GUARD %d %d\n", t->table, row);
                return false;
            }
            uint8_t *projected = replay_staged->bytes + out + at;
            memcpy(projected, pack->bytes + in + bytes + at, (size_t)t->width);
            unsigned before = *external;
            replay_fields(t->table, projected, pack->need_path, need_path);
            if (*external != before)
                fprintf(stderr, "LIVE_REPLAY_ROW_EXT %d %d\n", t->table, row);
        }
        in += 2 * bytes;
        out += bytes;
        if (t->sender_begin < 0) continue;
        size_t target_bytes = replay_append_bytes(t, false);
        if (out + target_bytes > REPLAY_BYTE_LIMIT) return false;
        uint8_t default_row[SPARSE_WIDTH];
        if (t->dense) {
            state_default(t->table, default_row, t->width);
            for (int64_t j = t->receiver_begin; j < t->receiver_end; j++)
                memcpy(replay_staged->bytes + out + (size_t)(j - t->receiver_begin) * t->width,
                       default_row, (size_t)t->width);
        }
        for (int64_t j = t->sender_begin; j < t->sender_end; j++) {
            const uint8_t *src = pack->bytes + in + (size_t)(j - t->sender_begin) * t->width;
            int64_t row = t->receiver_begin + j - t->sender_begin;
            if (t->dense) {
                if (!memcmp(src, default_row, (size_t)t->width)) continue;
                int64_t bias = t->table == T_C_root_symbols ? 9 : 0;
                row = live_node_id(t->index_domain, j - bias) + bias;
            }
            if (row < t->receiver_begin || row >= t->receiver_end) return false;
            uint8_t *dst = replay_staged->bytes + out + (size_t)(row - t->receiver_begin) * t->width;
            memcpy(dst, src, (size_t)t->width);
            unsigned before = *external;
            replay_fields(t->table, dst, pack->need_path, need_path);
            if (*external != before)
                fprintf(stderr, "LIVE_REPLAY_APPEND_EXT %d %" PRId64 "\n", t->table, j);
        }
        in += replay_append_bytes(t, true);
        out += target_bytes;
    }
    return true;
}

static int32_t replay_event_ref(int32_t value, int32_t delta) {
    return value < 0 ? value : value + delta;
}

static bool replay_stage_tape(const ReverseSlice *sender, const int64_t *at, int64_t need_path) {
    const ReplayPacket *pack = replay_packet;
    const OwnedTape *tape = &owned->side[WORKER];
    int32_t root = tape->count - 1, delta = root - pack->root;
    if (tape->count + pack->event_count > OWN_EVENTS ||
        owned->sites + pack->site_count > OWN_SITES ||
        tape->expansion_count + pack->clone_count > sizeof tape->expansion_clones / sizeof tape->expansion_clones[0])
        return false;
    replay_staged->first_child = replay_event_ref(pack->first_child, delta);
    replay_staged->last_child = replay_event_ref(pack->last_child, delta);
    for (int32_t i = 0; i < pack->event_count; i++) {
        OwnedEvent event = pack->events[i];
        event.first = replay_event_ref(event.first, delta);
        event.last = replay_event_ref(event.last, delta);
        event.next = replay_event_ref(event.next, delta);
        event.function = live_node_id(O_NODES, event.function);
        event.start_ns = 0;
        event.end_ns = 0;
        for (size_t d = 0; d < O_COUNT; d++) {
            event.begin[d] += at[d] - sender->begin[d];
            event.end[d] += at[d] - sender->begin[d];
        }
        replay_staged->events[i] = event;
    }
    for (size_t i = 0; i < pack->site_count; i++) {
        OwnedSite site = pack->sites[i];
        site.node = live_node_id(O_NODES, site.node);
        site.original = live_node_id(O_NODES, site.original);
        site.target = live_node_id(O_NODES, site.target);
        site.token = live_node_id(O_TOKENS, site.token);
        site.frame = site.frame == pack->need_path ? need_path : live_node_id(O_FRAMES, site.frame);
        site.before += at[O_EDGES] - sender->begin[O_EDGES];
        site.after += at[O_EDGES] - sender->begin[O_EDGES];
        replay_staged->sites[i] = site;
    }
    for (size_t i = 0; i < pack->clone_count; i++)
        replay_staged->clones[i] = (uint32_t)live_node_id(O_NODES, pack->clones[i]);
    return true;
}

static void replay_commit_tape(void) {
    ReplayPacket *pack = replay_packet;
    OwnedTape *tape = &owned->side[WORKER];
    OwnedEvent *root = &tape->events[tape->count - 1];
    root->first = replay_staged->first_child;
    root->last = replay_staged->last_child;
    memcpy(root + 1, replay_staged->events, (size_t)pack->event_count * sizeof *root);
    tape->count += pack->event_count;
    memcpy(owned->site + owned->sites, replay_staged->sites, pack->site_count * sizeof pack->sites[0]);
    owned->sites += pack->site_count;
    memcpy(tape->expansion_clones + tape->expansion_count, replay_staged->clones,
           pack->clone_count * sizeof pack->clones[0]);
    tape->expansion_count += pack->clone_count;
}

static uint8_t *replay_grow(GRef ref, int64_t width, int64_t end) {
    g_reserve(ref, 3, -1, 0, width, end);
    g_set_len(ref, 3, -1, 0, end);
    GArray array;
    memcpy(&array, g_address(ref), sizeof array);
    return array.data;
}

static void replay_commit_tables(GRef p, GRef c) {
    size_t cursor = 0;
    for (size_t i = 0; i < REPLAY_TABLES; i++) {
        const ReplayTablePlan *t = &replay_plan[i];
        GRef ref = delta_ref(g_address(p), g_address(c), t->table);
        OwnerRows existing = owner_rows(ref);
        uint8_t *rows = (uint8_t *)existing.data;
        for (size_t j = 0; j < t->mutation_count; j++)
            memcpy(rows + (size_t)t->mutation_ids[j] * t->width,
                   replay_staged->bytes + cursor + j * (size_t)t->width, (size_t)t->width);
        cursor += replay_mutation_bytes(t);
        if (t->receiver_begin >= 0) {
            rows = replay_grow(ref, t->width, t->receiver_end);
            size_t bytes = replay_append_bytes(t, false);
            memcpy(rows + (size_t)t->receiver_begin * t->width, replay_staged->bytes + cursor, bytes);
            cursor += bytes;
        }
    }
}

static void replay_commit_types(DeltaProgram *p, GRef p_ref, GRef c_ref) {
    OwnerRows types = owner_table(p_ref, c_ref, T_P_types);
    OwnerRows buckets = owner_table(p_ref, c_ref, T_P_type_buckets);
    OwnerRows prior_links = owner_table(p_ref, c_ref, T_P_type_links);
    SPARSE_REQUIRE(p->P_type_indexed == prior_links.len && buckets.len >= types.len);
    uint8_t *links = replay_grow(p->P_type_links, 16, types.len);
    for (int64_t id = p->P_type_indexed; id < types.len; id++) {
        const uint8_t *r = owner_row(types, id, 173);
        int64_t kind = cell64(r, 0);
        int64_t keys[] = {kind, cell64(r, 8), cell64(r, 16), cell64(r, 40),
                          kind == 5 ? -1 : cell64(r, 24)};
        uint64_t hash = UINT64_C(1469598103934665603);
        for (size_t k = 0; k < sizeof keys / sizeof keys[0]; k++) {
            hash = (hash ^ (uint64_t)keys[k]) * UINT64_C(1099511628211);
            hash ^= hash >> 29;
        }
        hash >>= 1;
        uint8_t *bucket = (uint8_t *)owner_row(buckets, hash & (uint64_t)(buckets.len - 1), 16);
        int64_t tail = cell64(bucket, 8);
        if (tail < 0) live_set_word(bucket, 0, id);
        else live_set_word(links + (size_t)tail * 16, 0, id);
        live_set_word(bucket, 8, id);
        live_set_word(links + (size_t)id * 16, 0, -1);
        live_set_word(links + (size_t)id * 16, 8, (int64_t)hash);
    }
    p->P_type_indexed = types.len;
}

static void replay_commit_spec_index(GRef p, GRef c) {
    OwnerRows specs = owner_table(p, c, T_C_specializations);
    OwnerRows owners = owner_table(p, c, T_C_specialization_rows);
    OwnerRows hash = owner_table(p, c, T_C_spec_hash_table);
    for (int64_t i = reverse_specs.first; i < specs.len; i++) {
        const uint8_t *row = owner_row(specs, i, 56);
        int64_t decl = cell64(row, 0);
        uint8_t *list = (uint8_t *)owner_row(owners, decl, 16);
        int64_t tail = cell64(list, 8);
        if (tail < 0) live_set_word(list, 0, i);
        else live_set_word((uint8_t *)owner_row(specs, tail, 56), 40, i);
        live_set_word(list, 8, i);
        uint64_t bucket = (uint64_t)cell64(row, 32) & (uint64_t)(hash.len - 1);
        SPARSE_REQUIRE(cell64(row, 48) == cell32(owner_row(hash, bucket, 4), 0));
        state_put32((uint8_t *)owner_row(hash, bucket, 4), 0, i);
    }
}

/* Stage all core rows, including the indexes that the receiver can rebuild.
   No checker arrays are touched before all structural guards have passed. */
static size_t replay_core_start;
static bool replay_stage_core(GRef p, GRef c, const ReverseSlice *sender,
                              const int64_t *at, unsigned *external) {
    size_t cursor = REPLAY_BYTE_LIMIT / 2;
    replay_core_start = cursor;
    if (!reverse_specs.count || reverse_specs.first != at[O_SPECS]) return false;
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        int64_t count = sender->end[table->domain] - sender->begin[table->domain];
        if (owner_table(p, c, table->table).len != at[table->domain] ||
            (size_t)count > (REPLAY_BYTE_LIMIT - cursor) / table->width) return false;
        for (int64_t i = 0; i < count; i++) {
            uint8_t *row = replay_staged->bytes + cursor;
            if (table->domain == O_SPECS) {
                if (count != reverse_specs.count) return false;
                memcpy(row, reverse_specs.rows[i], table->width);
            } else {
                unsigned before = *external;
                reverse_move_row(row, sender, t, i);
                if (*external != before)
                    fprintf(stderr, "LIVE_REPLAY_CORE_EXT %d %" PRId64 "\n", table->table, i);
            }
            cursor += table->width;
        }
    }
    return true;
}

static void replay_commit_core(GRef p, GRef c, const ReverseSlice *sender, const int64_t *at) {
    size_t cursor = replay_core_start;
    for (size_t t = 0; t < REVERSE_TABLES; t++) {
        const struct ReverseTable *table = &reverse_tables[t];
        int64_t first = at[table->domain];
        int64_t count = sender->end[table->domain] - sender->begin[table->domain];
        GRef ref = delta_ref(g_address(p), g_address(c), table->table);
        uint8_t *rows = replay_grow(ref, (int64_t)table->width, first + count);
        size_t bytes = (size_t)count * table->width;
        memcpy(rows + (size_t)first * table->width, replay_staged->bytes + cursor, bytes);
        cursor += bytes;
    }
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    for (size_t i = 0; i < reverse_node_count; i++)
        memcpy((uint8_t *)owner_row(nodes, reverse_node_patch[i].node, sizeof(LiveNode)),
               &reverse_node_prediction[i], sizeof(LiveNode));
}

static bool replay_prepare(GRef p, GRef c, const ReverseSlice *sender, const int64_t *at) {
    if (!replay_packet->valid || !reverse_node_guarded ||
        memcmp(at, replay_receiver_length, sizeof replay_receiver_length)) return false;
    int64_t common[O_COUNT];
    for (size_t d = 0; d < O_COUNT; d++)
        common[d] = sender->base[d] < owned->base[d] ? sender->base[d] : owned->base[d];
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    unsigned external = 0;
    reverse_relocation = (ReverseRelocation){common, sender->begin, at, sender->end, &external};
    bool tables = replay_stage_tables(p, c, checker->C_need_path, &external);
    unsigned table_externals = external;
    bool core = tables && replay_stage_core(p, c, sender, at, &external);
    unsigned core_externals = external - table_externals;
    bool tape = core && replay_stage_tape(sender, at, checker->C_need_path);
    reverse_relocation = (ReverseRelocation){0};
    fprintf(stderr, "LIVE_REPLAY_PREFLIGHT %d %d %d %u %u %u %" PRId64 "\n",
            tables, core, tape, table_externals, core_externals,
            external - table_externals - core_externals, checker->C_narrowed_count);
    return tables && core && tape && !external && checker->C_narrowed_count == 0;
}

static bool replay_skip_body(GRef p, GRef c, int64_t fn) {
    if (fn != 441229 || !replay_packet || !reverse_slice_enabled || !owned ||
        owned_side != WORKER || stream_stage != 1 || reverse_role() != 1)
        return false;
    uint64_t start = delta_ns();
    const OwnedTape *tape = &owned->side[WORKER];
    const int64_t *at = tape->events[tape->count - 1].begin;
    const ReverseSlice *sender = &reverse_slices[0];
    if (!__atomic_load_n(&sender->ready, __ATOMIC_ACQUIRE) ||
        !replay_prepare(p, c, sender, at) || !replay_install)
        return false;

    DeltaProgram *program = (DeltaProgram *)g_address(p);
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    replay_commit_core(p, c, sender, at);
    replay_commit_tables(p, c);
    OwnerRows direct = owner_table(p, c, T_P_node_extra_direct);
    OwnerRows extra = owner_table(p, c, T_P_node_extras);
    for (int64_t i = at[O_EXTRAS]; i < extra.len; i++) {
        int32_t row = cell32(owner_row(extra, i, 32), 0);
        uint8_t *slot = (uint8_t *)owner_row(direct, row, 4);
        SPARSE_REQUIRE(!cell32(slot, 0));
        state_put32(slot, 0, i + 1);
    }
    replay_commit_types(program, p, c);
    replay_commit_spec_index(p, c);
    /* The 78 imported effect lists all belong to completed functions. The
       membership table is used for recording effects in active functions. */
    checker->C_eff_fn0 = checker->C_eff_fn1 = -1;
    checker->C_flow_clock += sender->end[O_FLOW] - sender->begin[O_FLOW];
    replay_commit_tape();
    native_owner_frame_fast(2, fn, c);
    fprintf(stderr, "LIVE_REPLAY_INSTALLED %" PRId64 " %" PRIu64 " %d %zu\n",
            fn, delta_ns() - start, replay_packet->event_count, replay_packet->site_count);
    return true;
}
