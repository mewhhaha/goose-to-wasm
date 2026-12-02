/* Stage the non-node checker rows before an ordered CLI commit. */
typedef struct {
    unsigned table, width, worker_first, worker_end, ordered_first, ordered_end;
    unsigned copy_first, copy_count, patch_first, patch_count, rows, at;
} CorePlan;
typedef struct { unsigned worker, ordered, fields; } CorePatch;
typedef struct { unsigned offset, width; int domain; } CoreField;
#include "late-cli-core-layout.h"

typedef struct { int32_t target, token, frame, before, after; } CoreCall;
typedef struct { int32_t symbol, scope, key; } CoreName;
typedef struct {
    bool valid;
    unsigned calls, columns;
    uint8_t bytes[CORE_PACKET_BYTES], column_bytes[16];
    CoreCall call[4096];
    CoreName name[128];
    unsigned names;
} CorePacket;
static CorePacket *core_packet;
static uint8_t *core_staged;
static uint8_t core_columns[16];
static int64_t core_before_columns, core_before_names;
static bool core_worker_active;

static void cli_core_open(void) {
    if (!cli_node_transfer || !combined_first_getenv("GOOSE_CLI_CORE")) return;
    void *p = mmap(NULL, sizeof(CorePacket), PROT_READ | PROT_WRITE,
                   MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (p != MAP_FAILED) core_packet = p;
}

static void cli_core_call(int64_t target, int64_t token, int64_t frame, int64_t before, int64_t after) {
    if (!core_worker_active) return;
    if (core_packet->calls == CLI_COUNT(core_packet->call)) {
        core_worker_active = false;
        return;
    }
    core_packet->call[core_packet->calls++] = (CoreCall){target, token, frame, before, after};
}

static bool cli_core_worker_shape(GRef p, GRef c, bool done) {
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
        const CorePlan *plan = &core_plans[i];
        first_OwnerRows rows = first_owner_table(p, c, plan->table);
        if (rows.width != plan->width || rows.len != (done ? plan->worker_end : plan->worker_first)) {
            fprintf(stderr, "LIVE_CLI_CORE_GUARD W %u %" PRId64 " %" PRId64 "\n", plan->table, rows.len, rows.width);
            return false;
        }
    }
    return true;
}

static void cli_core_worker_entry(GRef p, GRef c) {
    if (!core_packet || !cli_core_worker_shape(p, c, false)) return;
    core_before_columns = first_owner_table(p, c, T_P_token_columns).len;
    core_before_names = first_owner_table(p, c, T_C_linked).len;
    core_worker_active = true;
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
        const CorePlan *plan = &core_plans[i];
        if (!plan->patch_count) continue;
        first_OwnerRows rows = first_owner_table(p, c, plan->table);
        uint8_t *out = core_packet->bytes + plan->at;
        for (size_t j = 0; j < plan->patch_count; ++j) {
            const CorePatch *patch = &core_patches[plan->patch_first + j];
            memcpy(out + j * plan->width, first_owner_row(rows, patch->worker, plan->width), plan->width);
        }
    }
}

static void cli_core_worker_done(GRef p, GRef c) {
    if (!core_worker_active) return;
    core_worker_active = false;
    if (!cli_core_worker_shape(p, c, true)) return;
    uint64_t start = first_delta_ns();
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
        const CorePlan *plan = &core_plans[i];
        first_OwnerRows rows = first_owner_table(p, c, plan->table);
        uint8_t *out = core_packet->bytes + plan->at + plan->patch_count * plan->width;
        for (size_t j = 0; j < plan->patch_count; ++j) {
            const CorePatch *patch = &core_patches[plan->patch_first + j];
            memcpy(out, first_owner_row(rows, patch->worker, plan->width), plan->width);
            out += plan->width;
        }
        for (size_t j = 0; j < plan->copy_count; ++j) {
            const CliMapRun *run = &core_copies[plan->copy_first + j];
            size_t bytes = (size_t)run->count * plan->width;
            memcpy(out, first_owner_row(rows, run->worker, plan->width), bytes);
            out += bytes;
        }
    }
    first_OwnerRows columns = first_owner_table(p, c, T_P_token_columns);
    int64_t growth = columns.len - core_before_columns;
    if (growth < 0 || growth > 2 || columns.width != 8) return;
    if (growth) memcpy(core_packet->column_bytes, first_owner_row(columns, core_before_columns, 8), growth * 8);
    core_packet->columns = growth;
    first_OwnerRows linked = first_owner_table(p, c, T_C_linked);
    first_OwnerRows scopes = first_owner_table(p, c, T_C_link_scopes);
    first_OwnerRows hashes = first_owner_table(p, c, T_C_name_hashes);
    if (linked.len - core_before_names != CORE_WORKER_NAMES) return;
    for (int64_t j = core_before_names; j < linked.len; ++j) {
        int32_t key = first_cell32(first_owner_row(linked, j, 4), 0);
        if (key < 0 || key >= scopes.len || key >= hashes.len) return;
        core_packet->name[core_packet->names++] = (CoreName){
            key, first_cell32(first_owner_row(scopes, key, 4), 0),
            first_cell32(first_owner_row(hashes, key, 4), 0)};
    }
    core_packet->valid = true; // Published by the node packet's release store.
    fprintf(stderr, "LIVE_CLI_CORE_PUBLISH %d %u %" PRIu64 "\n", CORE_PACKET_BYTES,
            core_packet->calls, first_delta_ns() - start);
}

static int64_t cli_core_id(int domain, int64_t id, bool *ok) {
    if (domain < CORE_TEXT) {
        uint16_t missing = 0;
        int64_t resolved = cli_translate_id(domain, id, 0, &missing);
        if (missing) *ok = false;
        return resolved;
    }
    const CliMap *map = &core_maps[domain - CORE_TEXT];
    if (id < map->first) return id;
    if (id < map->limit) {
        size_t lo = 0, hi = map->count;
        while (lo < hi) {
            size_t mid = lo + (hi - lo) / 2;
            const CliMapRun *run = &map->runs[mid];
            if (id < run->worker) hi = mid;
            else if (id >= (int64_t)run->worker + run->count) lo = mid + 1;
            else return (int64_t)run->ordered + id - run->worker;
        }
    }
    *ok = false;
    return id;
}

static void cli_core_fields(uint8_t *row, const CoreField *fields, size_t count, bool *ok) {
    for (size_t i = 0; i < count; ++i) {
        const CoreField *f = &fields[i];
        if (f->width == 8) first_live_set_word(row, f->offset, cli_core_id(f->domain, first_cell64(row, f->offset), ok));
        else first_state_put32(row, f->offset, cli_core_id(f->domain, first_cell32(row, f->offset), ok));
    }
}

static const CorePlan *core_plan_for(unsigned table) {
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i)
        if (core_plans[i].table == table) return &core_plans[i];
    abort();
}

static uint8_t *cli_core_tail(const CorePlan *plan, uint8_t *base) {
    return base + plan->at + 2 * plan->patch_count * plan->width;
}

static const uint8_t *cli_core_ordered_row(GRef p, GRef c, unsigned table, int64_t id) {
    const CorePlan *plan = core_plan_for(table);
    if (id < 0 || id >= plan->ordered_end) return NULL;
    if (id < plan->ordered_first) return first_owner_row(first_owner_table(p, c, table), id, plan->width);
    return cli_core_tail(plan, core_staged) + (size_t)(id - plan->ordered_first) * plan->width;
}

/* The only generated identifier spellings in this window encode a node ID. */
static bool cli_core_generated_text(const uint8_t *raw) {
    const CorePlan *plan = core_plan_for(T_P_text);
    int64_t first = first_cell32(raw, 8), end = first_cell32(raw, 12);
    static const char prefix[] = "__goose_result";
    const size_t width = sizeof prefix - 1;
    if (raw[30] != 1 || first < plan->worker_first || end > plan->worker_end || end - first <= (int64_t)width)
        return true;
    bool ok = true;
    int64_t moved = cli_core_id(CORE_TEXT, first, &ok);
    if (!ok || moved < plan->ordered_first || end - first > plan->ordered_end - moved) return false;
    uint8_t *text = cli_core_tail(plan, core_staged) + moved - plan->ordered_first;
    if (memcmp(text, prefix, width)) return true;
    int64_t node = 0;
    for (int64_t j = end - first; j > (int64_t)width;) {
        uint8_t ch = text[--j];
        if (ch < 'a' || ch > 'z' || node > INT32_MAX / 26) return false;
        node = node * 26 + ch - 'a';
    }
    int64_t projected = cli_core_id(CORE_NODES, node, &ok);
    if (!ok || projected < 0) return false;
    for (int64_t j = width; j < end - first; ++j) {
        text[j] = 'a' + projected % 26;
        projected /= 26;
        if ((j + 1 == end - first) != (projected == 0)) return false;
    }
    return true;
}

static bool cli_core_move(const CorePlan *plan, uint8_t *row, int64_t src, int64_t dst,
                          size_t ordinal, GRef p, GRef c) {
    bool ok = true;
#define WORD(off, ref) first_live_set_word(row, off, cli_core_id(CORE_##ref, first_cell64(row, off), &ok))
#define INT(off, ref) first_state_put32(row, off, cli_core_id(CORE_##ref, first_cell32(row, off), &ok))
#define FIELDS(domain) cli_core_fields(row, core_##domain##_refs, CLI_COUNT(core_##domain##_refs), &ok)
    switch (plan->table) {
    case T_P_tokens: {
        if (!cli_core_generated_text(row)) return false;
        FIELDS(tokens);
        int32_t end = first_cell32(row, 12), representative = first_cell32(row, 16);
        if (end > 0) first_state_put32(row, 12, cli_core_id(CORE_TEXT, end - 1, &ok) + 1);
        if (row[30] == 1 && representative > 0) {
            first_state_put32(row, 16, cli_core_id(CORE_TOKENS, representative - 1, &ok) + 1);
            const int64_t begin = first_cell32(row, 8), last = first_cell32(row, 12);
            const CorePlan *text = core_plan_for(T_P_text);
            if (begin < 0 || last < begin || last > text->ordered_end) return false;
            if (begin >= text->ordered_first) {
                uint32_t hash = 2166136261U;
                const uint8_t *name = cli_core_ordered_row(p, c, T_P_text, begin);
                if (!name) return false;
                for (int64_t n = 0; n < last - begin; ++n) hash = (hash ^ name[n]) * 16777619U;
                first_live_set_word(row, 0, hash);
            }
        } else INT(16, TEXT);
        break;
    }
    case T_P_types: {
        int64_t kind = first_cell64(row, 0);
        FIELDS(types);
        if (kind == 8 || kind == 9) { WORD(104, TYPES); }
        else { WORD(104, SYMBOLS); }
        break;
    }
    case T_P_symbols: {
        int64_t owner = first_cell64(row, 56);
        FIELDS(symbols);
        if (owner == CLI_WORKER_OWNER && first_cell64(row, 24) == CLI_ORDERED_SCOPES) {
            // A type parameter declared in the new specialization binds
            // to the current caller rather than the speculative caller.
            int64_t fn = first_cell64(row, 16);
            if (fn >= CLI_ORDERED_FIRST && fn < CLI_ORDERED_LIMIT) {
                first_LiveNode *nodes = cli_staged_nodes + CLI_COUNT(cli_patch_plan);
                if (nodes[fn - CLI_ORDERED_FIRST].kind == 42) first_live_set_word(row, 56, CLI_ORDERED_OWNER);
            }
        }
        break;
    }
    case T_P_node_extras: {
        int32_t key = first_cell32(row, 0);
        FIELDS(extras);
        if (key <= -2) first_state_put32(row, 0, -2 - cli_core_id(CORE_NODES, -2 - (int64_t)key, &ok));
        else INT(0, NODES);
        break;
    }
    case T_P_warnings: {
        const CorePlan *text = core_plan_for(T_P_messages);
        int64_t source = first_cell64(row, 40);
        if (source < text->worker_first || source >= text->worker_end) return false;
        first_live_set_word(row, 40, source - text->worker_first + text->ordered_first);
        break;
    }
    case T_C_scopes:
        FIELDS(scopes);
        for (unsigned off = 78; off < 94; off += 4) {
            int32_t key = first_cell32(row, off);
            if (key < 0) first_state_put32(row, off, -1 - cli_core_id(CORE_TOKENS, -1 - (int64_t)key, &ok));
        }
        break;
    case T_C_variables: FIELDS(variables); break;
    case T_C_roots: {
        int32_t key = first_cell32(row, 0);
        FIELDS(roots);
        if (key <= -10) first_state_put32(row, 0, -10 - cli_core_id(CORE_SYMBOLS, -10 - (int64_t)key, &ok));
        else INT(0, NODES);
        break;
    }
    case T_C_effects: FIELDS(effects); break;
    case T_C_return_roots: FIELDS(returns); break;
    case T_C_specializations: FIELDS(specializations); break;
    case T_C_bindings: FIELDS(bindings); break;
    case T_C_need_frames:
        if (src == plan->worker_first && dst == plan->ordered_first) {
            if (first_cell64(row, 8) != CLI_WORKER_PATH) return false;
            WORD(0, NODES);
            first_live_set_word(row, 8, CLI_ORDERED_PATH);
        } else FIELDS(frames);
        break;
    case T_C_syntax_nodes: {
        first_LiveNode raw, projected;
        memcpy(&raw, row, sizeof raw);
        if (cli_translate_node(&projected, &raw, CLI_ALL_FIELDS, core_syntax_tags[ordinal])) return false;
        memcpy(row, &projected, sizeof projected);
        break;
    }
    }
#undef FIELDS
#undef INT
#undef WORD
    return ok;
}

static bool cli_core_patch(const CorePlan *plan, uint8_t *to, const uint8_t *entry,
                           const uint8_t *w_before, const uint8_t *w_after,
                           const CorePatch *patch, GRef p, GRef c) {
    uint8_t old[173], updated[173];
    const CoreField *fields;
    size_t count;
#define PARTS(name) do { fields = core_##name##_parts; count = CLI_COUNT(core_##name##_parts); } while (0)
    if (plan->table == T_P_types) PARTS(types);
    else if (plan->table == T_C_scopes) PARTS(scopes);
    else PARTS(variables);
#undef PARTS
    memcpy(old, w_before, plan->width);
    memcpy(updated, w_after, plan->width);
    if (!cli_core_move(plan, old, patch->worker, patch->ordered, 0, p, c) ||
        !cli_core_move(plan, updated, patch->worker, patch->ordered, 0, p, c)) return false;
    memcpy(to, entry, plan->width);
    for (size_t j = 0; j < count; ++j) {
        if (!(patch->fields & (1U << j))) continue;
        const CoreField *field = &fields[j];
        const size_t off = field->offset;
        if (!memcmp(updated + off, entry + off, field->width)) continue;
        if (memcmp(old + off, entry + off, field->width)) return false;
        memcpy(to + off, updated + off, field->width);
    }
    return true;
}

typedef struct { int64_t first, position; } CoreInsert;
static uint8_t *core_edges;

static int cli_core_compare_inserts(const void *l, const void *r) {
    const CoreInsert *a = l, *b = r;
    if (a->first != b->first) return (a->first > b->first) - (a->first < b->first);
    return (a->position > b->position) - (a->position < b->position);
}

static bool cli_core_keep_edge(int64_t frame) {
    bool ok = true;
    int64_t move = cli_core_id(CORE_FRAMES, frame, &ok);
    return ok && move >= core_plan_for(T_C_need_frames)->ordered_first;
}

static bool cli_core_edge(uint8_t *row, int64_t target, int64_t token, int64_t frame) {
    bool ok = true;
    first_live_set_word(row, 0, cli_core_id(CORE_NODES, target, &ok));
    first_live_set_word(row, 8, cli_core_id(CORE_TOKENS, token, &ok));
    first_live_set_word(row, 16, cli_core_id(CORE_FRAMES, frame, &ok));
    return ok;
}

static bool cli_core_stage_edges(GRef p, GRef c) {
    first_OwnerRows nodes = first_owner_table(p, c, T_P_nodes);
    const CorePlan *plan = core_plan_for(T_C_need_edges);
    const uint8_t *raw = cli_core_tail(plan, core_packet->bytes);
    CoreInsert insert[CLI_COUNT(core_packet->call)];
    size_t count = 0;
    for (size_t i = 0; i < core_packet->calls; ++i) {
        const CoreCall *site = &core_packet->call[i];
        if (!cli_core_keep_edge(site->frame)) continue;
        bool ok = true;
        int64_t moved = cli_core_id(CORE_NODES, site->target, &ok);
        if (!ok || moved < 0 || moved >= nodes.len ||
            !(first_cell64(first_owner_row(nodes, moved, 64), 8) & 256)) continue;
        if (site->before < 0 || site->after < site->before || (unsigned)site->before < plan->worker_first ||
            (unsigned)site->after > plan->worker_end) return false;
        bool present = false;
        for (int64_t j = site->before; j < site->after; ++j) {
            const uint8_t *edge = raw + (size_t)(j - plan->worker_first) * 24;
            if (first_cell64(edge, 0) == site->target && first_cell64(edge, 8) == site->token &&
                first_cell64(edge, 16) == site->frame) { present = true; break; }
        }
        if (!present) insert[count++] = (CoreInsert){site->before, i};
    }
    qsort(insert, count, sizeof *insert, cli_core_compare_inserts);
    size_t used = 0, restored = 0;
    const size_t capacity = plan->ordered_end - plan->ordered_first;
    core_edges = malloc(capacity * 24);
    if (!core_edges) return false;
    for (unsigned j = plan->worker_first; j <= plan->worker_end; ++j) {
        while (restored < count && insert[restored].first == j) {
            const CoreCall *site = &core_packet->call[insert[restored++].position];
            if (used == capacity || !cli_core_edge(core_edges + used++ * 24, site->target, site->token, site->frame))
                return false;
        }
        if (j == plan->worker_end) break;
        const uint8_t *edge = raw + (size_t)(j - plan->worker_first) * 24;
        int64_t frame = first_cell64(edge, 16);
        if (!cli_core_keep_edge(frame)) continue;
        if (used == capacity || !cli_core_edge(core_edges + used++ * 24, first_cell64(edge, 0), first_cell64(edge, 8), frame))
            return false;
    }
    return restored == count && used == capacity;
}

/* The frozen capacity is sufficient for the new entries. Update the
 * ordered chains from entry heads and original allocation order. */
typedef struct { int64_t key, value, head; } CoreLink;
static CoreLink core_spec_chains[128], core_spec_buckets[128], core_spec_prefix[128];
static size_t core_spec_chain_count, core_spec_bucket_count, core_spec_prefix_count;
static CoreLink core_name_buckets[128];
static CoreName core_ordered_names[CORE_ORDERED_NAMES];
static size_t core_name_bucket_count, core_name_count;

static CoreLink *cli_core_link(CoreLink *entries, size_t *count, size_t limit, int64_t key,
                              int64_t initial, int64_t head) {
    for (size_t i = 0; i < *count; ++i)
        if (entries[i].key == key) return &entries[i];
    if (*count == limit) return NULL;
    CoreLink *entry = &entries[(*count)++];
    *entry = (CoreLink){key, initial, head};
    return entry;
}

static bool cli_core_stage_specs(GRef p, GRef c) {
    first_OwnerRows owners = first_owner_table(p, c, T_C_specialization_rows);
    first_OwnerRows buckets = first_owner_table(p, c, T_C_spec_hash_table);
    const CorePlan *plan = core_plan_for(T_C_specializations);
    if (buckets.len <= 2 * plan->ordered_end || (buckets.len & (buckets.len - 1))) return false;
    uint8_t *tail = cli_core_tail(plan, core_staged);
    core_spec_chain_count = core_spec_bucket_count = core_spec_prefix_count = 0;
    for (unsigned id = plan->ordered_first; id < plan->ordered_end; ++id) {
        uint8_t *row = tail + (size_t)(id - plan->ordered_first) * 56;
        int64_t decl = first_cell64(row, 0);
        if (decl < 0 || decl >= owners.len) return false;
        const uint8_t *prior = first_owner_row(owners, decl, 16);
        CoreLink *chain = cli_core_link(core_spec_chains, &core_spec_chain_count, CLI_COUNT(core_spec_chains),
                                        decl, first_cell64(prior, 8), first_cell64(prior, 0));
        if (!chain) return false;
        if (chain->value < 0) chain->head = id;
        else if (chain->value < plan->ordered_first) {
            if (!cli_core_link(core_spec_prefix, &core_spec_prefix_count, CLI_COUNT(core_spec_prefix), chain->value, id, 0))
                return false;
        } else first_live_set_word(tail + (size_t)(chain->value - plan->ordered_first) * 56, 40, id);
        chain->value = id;
        first_live_set_word(row, 40, -1);
        size_t slot = (uint64_t)first_cell64(row, 32) & (uint64_t)(buckets.len - 1);
        CoreLink *index = cli_core_link(core_spec_buckets, &core_spec_bucket_count, CLI_COUNT(core_spec_buckets),
                                        slot, first_cell32(first_owner_row(buckets, slot, 4), 0), 0);
        if (!index) return false;
        first_live_set_word(row, 48, index->value);
        index->value = id;
    }
    return true;
}

static bool cli_core_stage_names(GRef p, GRef c) {
    first_OwnerRows buckets = first_owner_table(p, c, T_C_name_table);
    first_OwnerRows linked = first_owner_table(p, c, T_C_linked);
    const CorePlan *plan = core_plan_for(T_P_symbols);
    if (buckets.len <= linked.len + CORE_ORDERED_NAMES || (buckets.len & (buckets.len - 1))) return false;
    uint8_t *tail = cli_core_tail(plan, core_staged);
    core_name_count = core_name_bucket_count = 0;
    for (size_t j = 0; j < core_packet->names; ++j) {
        CoreName raw = core_packet->name[j];
        bool ok = true;
        int64_t symbol = cli_core_id(CORE_SYMBOLS, raw.symbol, &ok);
        if (!ok) continue;
        int64_t scope = cli_core_id(CORE_SCOPES, raw.scope, &ok);
        if (!ok || scope < 0 || symbol < plan->ordered_first || symbol >= plan->ordered_end ||
            core_name_count == CLI_COUNT(core_ordered_names)) return false;
        uint64_t hash = (uint64_t)raw.key * UINT64_C(11400714819323198485) ^ (uint64_t)scope * UINT64_C(14029467366897019727);
        size_t slot = (hash ^ (hash >> 31)) & (uint64_t)(buckets.len - 1);
        CoreLink *index = cli_core_link(core_name_buckets, &core_name_bucket_count, CLI_COUNT(core_name_buckets),
                                        slot, first_cell32(first_owner_row(buckets, slot, 4), 0), 0);
        if (!index) return false;
        first_live_set_word(tail + (size_t)(symbol - plan->ordered_first) * 112, 88, index->value);
        core_ordered_names[core_name_count++] = (CoreName){symbol, scope, raw.key};
        index->value = symbol;
    }
    return core_name_count == CORE_ORDERED_NAMES;
}

static void cli_core_dispose(void) {
    free(core_edges);
    free(core_staged);
    core_edges = core_staged = NULL;
}

static void cli_core_stage(GRef p, GRef c) {
    if (!core_packet || !core_packet->valid) return;
    uint64_t start = first_delta_ns();
    core_staged = malloc(CORE_PACKET_BYTES);
    if (!core_staged) return;
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
        const CorePlan *plan = &core_plans[i];
        first_OwnerRows entry = first_owner_table(p, c, plan->table);
        if (entry.len != plan->ordered_first || entry.width != plan->width) {
            fprintf(stderr, "LIVE_CLI_CORE_GUARD P %u %" PRId64 " %" PRId64 "\n", plan->table, entry.len, entry.width);
            goto reject;
        }
        const uint8_t *raw = core_packet->bytes + plan->at;
        uint8_t *out = core_staged + plan->at;
        for (size_t j = 0; j < plan->patch_count; ++j) {
            const CorePatch *patch = &core_patches[plan->patch_first + j];
            if (!cli_core_patch(plan, out + j * plan->width, first_owner_row(entry, patch->ordered, plan->width),
                                raw + j * plan->width, raw + (j + plan->patch_count) * plan->width, patch, p, c)) {
                fprintf(stderr, "LIVE_CLI_CORE_PATCH_FAIL %u %u\n", plan->table, patch->ordered);
                goto reject;
            }
        }
        const size_t skip = 2 * plan->patch_count * plan->width;
        raw += skip;
        out += skip;
        memcpy(out, raw, (size_t)plan->rows * plan->width);
        size_t ordinal = 0;
        for (size_t j = 0; j < plan->copy_count; ++j) {
            const CliMapRun *run = &core_copies[plan->copy_first + j];
            for (unsigned k = 0; k < run->count; ++k, ++ordinal) {
                if (!cli_core_move(plan, out + ordinal * plan->width, run->worker + k, run->ordered + k, ordinal, p, c)) {
                    fprintf(stderr, "LIVE_CLI_CORE_TRANSLATE_FAIL %u %u\n", plan->table, run->worker + k);
                    goto reject;
                }
            }
        }
    }
    core_before_columns = first_owner_table(p, c, T_P_token_columns).len;
    for (size_t i = 0; i < core_packet->columns; ++i) {
        const uint8_t *from = core_packet->column_bytes + i * 8;
        uint8_t *to = core_columns + i * 8;
        bool ok = true;
        first_state_put32(to, 0, cli_core_id(CORE_TOKENS, first_cell32(from, 0), &ok));
        first_state_put32(to, 4, first_cell32(from, 4));
        if (!ok) goto reject;
    }
    bool names = cli_core_stage_names(p, c), specs = cli_core_stage_specs(p, c), edges = cli_core_stage_edges(p, c);
    if (!names || !specs || !edges) {
        fprintf(stderr, "LIVE_CLI_CORE_INDEX_FAIL %d %d %d\n", names, specs, edges);
        goto reject;
    }
    fprintf(stderr, "LIVE_CLI_CORE_STAGED %" PRIu64 " %zu %u\n",
            first_delta_ns() - start, CLI_COUNT(core_plans), core_packet->columns);
    return;
reject:
    cli_core_dispose();
}

static size_t cli_core_audit_index(GRef p, GRef c) {
    size_t errors = 0;
    first_OwnerRows specs = first_owner_table(p, c, T_C_specializations);
    first_OwnerRows owners = first_owner_table(p, c, T_C_specialization_rows);
    first_OwnerRows buckets = first_owner_table(p, c, T_C_spec_hash_table);
    for (size_t i = 0; i < core_spec_prefix_count; ++i) {
        const CoreLink *link = &core_spec_prefix[i];
        errors += first_cell64(first_owner_row(specs, link->key, 56), 40) != link->value;
    }
    for (size_t i = 0; i < core_spec_chain_count; ++i) {
        const CoreLink *link = &core_spec_chains[i];
        const uint8_t *ordinary = first_owner_row(owners, link->key, 16);
        errors += first_cell64(ordinary, 0) != link->head || first_cell64(ordinary, 8) != link->value;
    }
    for (size_t i = 0; i < core_spec_bucket_count; ++i) {
        const CoreLink *link = &core_spec_buckets[i];
        errors += first_cell32(first_owner_row(buckets, link->key, 4), 0) != link->value;
    }
    first_OwnerRows scopes = first_owner_table(p, c, T_C_link_scopes);
    first_OwnerRows hashes = first_owner_table(p, c, T_C_name_hashes);
    first_OwnerRows linked = first_owner_table(p, c, T_C_linked);
    if (linked.len < (int64_t)core_name_count) return errors + 1;
    for (size_t i = 0; i < core_name_count; ++i) {
        const CoreName *name = &core_ordered_names[i];
        int64_t slot = linked.len - (int64_t)core_name_count + (int64_t)i;
        errors += first_cell32(first_owner_row(scopes, name->symbol, 4), 0) != name->scope;
        errors += first_cell32(first_owner_row(hashes, name->symbol, 4), 0) != name->key;
        errors += first_cell32(first_owner_row(linked, slot, 4), 0) != name->symbol;
    }
    buckets = first_owner_table(p, c, T_C_name_table);
    for (size_t i = 0; i < core_name_bucket_count; ++i) {
        const CoreLink *link = &core_name_buckets[i];
        errors += first_cell32(first_owner_row(buckets, link->key, 4), 0) != link->value;
    }
    return errors;
}

static void cli_core_audit(GRef p, GRef c) {
    if (!core_staged) return;
    if (cli_transfer_audit) {
        uint64_t start = first_delta_ns();
        size_t mismatches = 0, changed = 0, appended = 0;
        for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
            const CorePlan *plan = &core_plans[i];
            first_OwnerRows after = first_owner_table(p, c, plan->table);
            if (after.len != plan->ordered_end || after.width != plan->width) {
                fprintf(stderr, "LIVE_CLI_CORE_AUDIT_SHAPE %u\n", plan->table);
                ++mismatches;
                continue;
            }
            const uint8_t *out = core_staged + plan->at;
            size_t bad = 0;
            for (size_t j = 0; j < plan->patch_count; ++j) {
                const CorePatch *patch = &core_patches[plan->patch_first + j];
                bad += memcmp(out + j * plan->width, first_owner_row(after, patch->ordered, plan->width), plan->width) != 0;
            }
            changed += plan->patch_count;
            out = cli_core_tail(plan, core_staged);
            if (plan->table == T_C_need_edges) {
                for (unsigned j = plan->ordered_first; j < plan->ordered_end; ++j) {
                    const uint8_t *row = first_owner_row(after, j, 24);
                    bad += memcmp(row, core_edges + (size_t)(j - plan->ordered_first) * 24, 24) != 0;
                }
            } else {
                unsigned at = plan->ordered_first;
                for (size_t j = 0; j < plan->copy_count; ++j) {
                    const CliMapRun *run = &core_copies[plan->copy_first + j];
                    for (; at < run->ordered; ++at) {
                        SPARSE_REQUIRE(plan->table == T_C_reparse_body_node);
                        bad += first_cell32(first_owner_row(after, at, 4), 0) != -1;
                    }
                    for (unsigned k = 0; k < run->count; ++k, ++at) {
                        const uint8_t *row = first_owner_row(after, at, plan->width);
                        if (memcmp(row, out, plan->width)) {
                            if (bad < 3) {
                                size_t b = 0;
                                while (out[b] == row[b]) ++b;
                                fprintf(stderr, "LIVE_CLI_CORE_AUDIT_ROW %u %u %zu %u %u\n", plan->table, at, b, out[b], row[b]);
                            }
                            ++bad;
                        }
                        out += plan->width;
                    }
                }
                for (; at < plan->ordered_end; ++at) {
                    SPARSE_REQUIRE(plan->table == T_C_reparse_body_node);
                    bad += first_cell32(first_owner_row(after, at, 4), 0) != -1;
                }
            }
            appended += plan->ordered_end - plan->ordered_first;
            fprintf(stderr, "LIVE_CLI_CORE_TABLE %u %u %u %zu\n", plan->table,
                    plan->ordered_end - plan->ordered_first, plan->patch_count, bad);
            mismatches += bad;
        }
        first_OwnerRows columns = first_owner_table(p, c, T_P_token_columns);
        mismatches += columns.len != core_before_columns + core_packet->columns;
        if (core_packet->columns && columns.len >= core_before_columns + core_packet->columns)
            mismatches += memcmp(first_owner_row(columns, core_before_columns, 8), core_columns, core_packet->columns * 8) != 0;
        const size_t indexes = cli_core_audit_index(p, c);
        fprintf(stderr, "LIVE_CLI_CORE_AUDIT %zu %zu %zu %zu %" PRIu64 "\n",
                appended, changed, mismatches, indexes, first_delta_ns() - start);
    }
    cli_core_dispose();
}
