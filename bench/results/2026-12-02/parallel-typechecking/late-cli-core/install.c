/* Frozen-input commit path for the staged CLI specialization. */
typedef struct {
    unsigned table, width, worker_end, ordered_first, ordered_end;
    int domain, fill;
    unsigned at, count;
} InstallIndexPlan;
typedef struct { unsigned worker, ordered; } InstallIndexRow;
typedef struct { size_t length; uint8_t library; uint32_t hash[8]; } InstallSource;
#include "late-cli-install-layout.h"

typedef struct {
    unsigned fingerprint;
    bool valid;
    int64_t flow_begin, flow_end, expansion_begin, expansion_end, indexed;
    int64_t index[CLI_INDEX_ROWS];
} InstallPacket;
static InstallPacket *cli_install_packet;
static int64_t cli_index_values[CLI_INDEX_ROWS];
static bool cli_install_valid, cli_install_apply;

static bool cli_install_fingerprint(GRef p, GRef c) {
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    unsigned a1, b1, c1, d1, a7, b7, c7, d7;
    if (!__get_cpuid(1, &a1, &b1, &c1, &d1) || !(c1 & (1u << 9)) || !(c1 & (1u << 19)) ||
        !__get_cpuid_count(7, 0, &a7, &b7, &c7, &d7) || !(b7 & (1u << 29))) return false;
    static const uint32_t words[64] = {CLI_SHA_CONSTANTS};
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    if (program->P_optimization || !program->P_wide || !program->P_library || program->P_c_host ||
        program->P_debug || program->P_check_only || program->P_unwinding) return false;
    first_OwnerRows sources = first_owner_table(p, c, T_P_sources);
    first_OwnerRows text = first_owner_table(p, c, T_P_text);
    if (sources.len != CLI_COUNT(cli_input_sources) || sources.width != 65) return false;
    for (size_t i = 0; i < CLI_COUNT(cli_input_sources); ++i) {
        const InstallSource *input = &cli_input_sources[i];
        const uint8_t *row = first_owner_row(sources, i, 65);
        int64_t start = first_cell64(row, 16), len = first_cell64(row, 24);
        if (start < 0 || len < 0 || (uint64_t)len != input->length ||
            start > text.len || len > text.len - start || row[64] != input->library) return false;
        const uint8_t *bytes = text.data + start;
        size_t full = (size_t)len & ~(size_t)63;
        uint32_t hash[8] = {0x6a09e667U,0xbb67ae85U,0x3c6ef372U,0xa54ff53aU,
                            0x510e527fU,0x9b05688cU,0x1f83d9abU,0x5be0cd19U};
        if (full) g_sha256_blocks_x86(bytes, full, hash, words);
        uint8_t tail[128] = {0};
        size_t used = (size_t)len - full, extent = used < 56 ? 64 : 128;
        memcpy(tail, bytes + full, used);
        tail[used] = 128;
        for (size_t j = 0; j < 8; ++j) tail[extent - 1 - j] = ((uint64_t)len * 8) >> (8 * j);
        g_sha256_blocks_x86(tail, extent, hash, words);
        if (memcmp(hash, input->hash, sizeof hash)) return false;
    }
    return true;
#else
    return false;
#endif
}

static void cli_install_hash(GRef p, GRef c) {
    unsigned unclaimed = 0;
    if (!cli_install_packet || !__atomic_compare_exchange_n(&cli_install_packet->fingerprint, &unclaimed, 3,
                                                            false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) return;
    uint64_t now = first_delta_ns();
    bool matching = cli_install_fingerprint(p, c);
    __atomic_store_n(&cli_install_packet->fingerprint, matching ? 1 : 2, __ATOMIC_RELEASE);
    fprintf(stderr, "LIVE_CLI_INSTALL_INPUTS %d %" PRIu64 "\n", matching, first_delta_ns() - now);
}

static void cli_install_open(GRef p, GRef c) {
    const char *mode = combined_first_getenv("GOOSE_CLI_INSTALL");
    if (!core_packet || !mode) return;
    void *rows = mmap(NULL, sizeof(InstallPacket), PROT_READ | PROT_WRITE,
                      MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (rows == MAP_FAILED) return;
    cli_install_packet = rows;
    cli_install_apply = strcmp(mode, "stage") != 0;
    if (!strcmp(mode, "sync")) cli_install_hash(p, c);
}

static void cli_install_worker_entry(GRef c) {
    if (!cli_install_packet || !core_worker_active) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    cli_install_packet->flow_begin = checker->C_flow_clock;
    cli_install_packet->expansion_begin = checker->C_expansion_nodes;
}

static void cli_install_worker_done(GRef p, GRef c) {
    if (!cli_install_packet || !core_packet->valid) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    for (size_t i = 0; i < CLI_COUNT(cli_indexes); ++i) {
        const InstallIndexPlan *plan = &cli_indexes[i];
        first_OwnerRows rows = first_owner_table(p, c, plan->table);
        if (rows.len != plan->worker_end || rows.width != plan->width) return;
        for (size_t j = 0; j < plan->count; ++j) {
            size_t k = plan->at + j;
            const uint8_t *raw = first_owner_row(rows, cli_index_rows[k].worker, plan->width);
            cli_install_packet->index[k] = plan->width == 4 ? first_cell32(raw, 0) : first_cell64(raw, 0);
        }
    }
    cli_install_packet->flow_end = checker->C_flow_clock;
    cli_install_packet->expansion_end = checker->C_expansion_nodes;
    cli_install_packet->indexed = program->P_type_indexed;
    cli_install_packet->valid = true;
}

typedef struct { int32_t owner, count; int64_t first, last; } InstallList;
static InstallList cli_effect_heads[1024], cli_return_heads[1024];
static int64_t cli_effect_end, cli_return_end, cli_type_count, cli_flow_end, cli_expansions;

static bool cli_stage_list(GRef p, GRef c, int table, int list_table,
                           InstallList *heads, size_t capacity, int64_t *end) {
    const CorePlan *plan = core_plan_for(table);
    first_OwnerRows previous = first_owner_table(p, c, list_table);
    *end = previous.len;
    memset(heads, 0xff, capacity * sizeof *heads);
    const uint8_t *tail = cli_core_tail(plan, core_staged);
    size_t occupied = 0;
    for (unsigned i = plan->ordered_first; i < plan->ordered_end; ++i, tail += plan->width) {
        int64_t owner = first_cell64(tail, 0);
        if (owner < 0 || owner >= CLI_ORDERED_LIMIT) return false;
        unsigned slot = ((uint32_t)owner * 2654435761U) & (capacity - 1);
        while (heads[slot].owner >= 0 && heads[slot].owner != owner) slot = (slot + 1) & (capacity - 1);
        InstallList *row = &heads[slot];
        if (row->owner < 0) {
            if (++occupied == capacity) return false;
            row->owner = owner;
            row->count = 0;
            if (owner < previous.len) {
                const uint8_t *before = first_owner_row(previous, owner, 20);
                row->first = first_cell64(before, 0);
                row->last = first_cell64(before, 8);
                row->count = first_cell32(before, 16);
            }
        }
        if (row->last >= 0 && row->last < plan->ordered_first) return false; // Would edit an old link.
        if (row->first < 0) row->first = i;
        row->last = i;
        row->count += table == T_C_effects;
        if (owner >= *end) *end = owner + 1;
    }
    return true;
}

static void cli_install_stage(GRef p, GRef c) {
    if (!core_staged || !cli_install_packet || !cli_install_packet->valid ||
        __atomic_load_n(&cli_install_packet->fingerprint, __ATOMIC_ACQUIRE) != 1) return;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    const CorePlan *types = core_plan_for(T_P_types);
    bool ok = true;
    cli_flow_end = cli_core_id(CORE_FLOW, cli_install_packet->flow_end, &ok);
    int64_t flow_start = cli_core_id(CORE_FLOW, cli_install_packet->flow_begin + 1, &ok) - 1;
    cli_expansions = cli_install_packet->expansion_end - cli_install_packet->expansion_begin;
    if (!ok || flow_start != checker->C_flow_clock ||
        cli_flow_end < checker->C_flow_clock || cli_expansions < 0 ||
        cli_expansions > program->P_expansion_limit - checker->C_expansion_nodes) {
        fprintf(stderr, "LIVE_CLI_INSTALL_SCALAR_GUARD %d %" PRId64 " %" PRId64 "\n",
                ok, flow_start, checker->C_flow_clock);
        return;
    }
    cli_type_count = program->P_type_indexed;
    for (int64_t j = types->worker_first; j < cli_install_packet->indexed; ++j) {
        bool mapped = true;
        int64_t id = cli_core_id(CORE_TYPES, j, &mapped);
        if (mapped && id >= cli_type_count) cli_type_count = id + 1;
    }
    if (cli_type_count > types->ordered_end) return;
    for (size_t i = 0; i < CLI_COUNT(cli_indexes); ++i) {
        const InstallIndexPlan *plan = &cli_indexes[i];
        first_OwnerRows table = first_owner_table(p, c, plan->table);
        if (table.len != plan->ordered_first || table.width != plan->width) return;
        for (size_t j = 0; j < plan->count; ++j) {
            size_t k = plan->at + j;
            cli_index_values[k] = cli_core_id(plan->domain, cli_install_packet->index[k], &ok);
        }
    }
    const bool effect = cli_stage_list(p, c, T_C_effects, T_C_effect_lists,
                                      cli_effect_heads, CLI_COUNT(cli_effect_heads), &cli_effect_end);
    const bool returns = cli_stage_list(p, c, T_C_return_roots, T_C_return_root_lists,
                                       cli_return_heads, CLI_COUNT(cli_return_heads), &cli_return_end);
    if (!ok || !effect || !returns) {
        fprintf(stderr, "LIVE_CLI_INSTALL_INDEX_GUARD %d %d %d\n", ok, effect, returns);
        return;
    }
    first_OwnerRows active = first_owner_table(p, c, T_C_checking);
    for (int64_t j = 0; j < checker->C_checking_count; ++j) {
        const uint8_t *frame = first_owner_row(active, j, 56);
        int64_t function = first_cell64(frame, 0);
        for (size_t k = 0; k < CLI_COUNT(cli_effect_heads); ++k)
            if (cli_effect_heads[k].owner == function) return;
    }
    cli_install_valid = true;
    fputs("LIVE_CLI_INSTALL_STAGED\n", stderr);
}

static uint8_t *cli_install_size(GRef p, GRef c, int table, int64_t width, int64_t length) {
    return first_replay_grow(first_delta_ref(g_address(p), g_address(c), table), width, length);
}

static void cli_install_primary(GRef p, GRef c) {
    uint8_t *nodes = cli_install_size(p, c, T_P_nodes, 64, CLI_ORDERED_LIMIT);
    for (size_t i = 0; i < CLI_COUNT(cli_patch_plan); ++i)
        memcpy(nodes + (size_t)cli_patch_plan[i].ordered * 64, &cli_staged_nodes[i], 64);
    memcpy(nodes + (size_t)CLI_ORDERED_FIRST * 64, cli_staged_nodes + CLI_COUNT(cli_patch_plan),
           (CLI_ORDERED_LIMIT - CLI_ORDERED_FIRST) * 64);
    for (size_t i = 0; i < CLI_COUNT(core_plans); ++i) {
        const CorePlan *plan = &core_plans[i];
        uint8_t *out = cli_install_size(p, c, plan->table, plan->width, plan->ordered_end);
        const uint8_t *rows = core_staged + plan->at;
        for (size_t j = 0; j < plan->patch_count; ++j) {
            const CorePatch *patch = &core_patches[plan->patch_first + j];
            memcpy(out + (size_t)patch->ordered * plan->width, rows + j * plan->width, plan->width);
        }
        size_t bytes = (size_t)(plan->ordered_end - plan->ordered_first) * plan->width;
        const uint8_t *tail = cli_core_tail(plan, core_staged);
        if (plan->table == T_C_reparse_body_node) {
            memset(out, 0xff, bytes);
            for (size_t j = 0; j < plan->copy_count; ++j) {
                const CliMapRun *segment = &core_copies[plan->copy_first + j];
                size_t n = segment->count * plan->width;
                memcpy(out + segment->ordered * plan->width, tail, n);
                tail += n;
            }
        } else {
            if (plan->table == T_C_need_edges) tail = core_edges;
            memcpy(out + (size_t)plan->ordered_first * plan->width, tail, bytes);
        }
    }
    if (core_packet->columns) {
        uint8_t *columns = cli_install_size(p, c, T_P_token_columns, 8, core_before_columns + core_packet->columns);
        memcpy(columns + core_before_columns * 8, core_columns, core_packet->columns * 8);
    }
}

static void cli_install_views(GRef p, GRef c) {
    for (size_t i = 0; i < CLI_COUNT(cli_indexes); ++i) {
        const InstallIndexPlan *plan = &cli_indexes[i];
        uint8_t *rows = cli_install_size(p, c, plan->table, plan->width, plan->ordered_end);
        for (unsigned j = plan->ordered_first; j < plan->ordered_end; ++j) {
            if (plan->width == 8) first_live_set_word(rows, (size_t)j * 8, plan->fill);
            else first_state_put32(rows, (size_t)j * 4, plan->fill);
        }
        for (size_t j = 0; j < plan->count; ++j) {
            size_t k = plan->at + j;
            if (plan->width == 8) first_live_set_word(rows, (size_t)cli_index_rows[k].ordered * 8, cli_index_values[k]);
            else first_state_put32(rows, (size_t)cli_index_rows[k].ordered * 4, cli_index_values[k]);
        }
    }
}

static void cli_install_list(GRef p, GRef c, int table, const InstallList *heads, size_t capacity, int64_t end) {
    int64_t prior = first_owner_table(p, c, table).len;
    uint8_t *rows = cli_install_size(p, c, table, 20, end);
    for (int64_t i = prior; i < end; ++i) {
        uint8_t *row = rows + i * 20;
        first_live_set_word(row, 0, -1);
        first_live_set_word(row, 8, -1);
        first_state_put32(row, 16, 0);
    }
    for (size_t j = 0; j < capacity; ++j) {
        const InstallList *head = &heads[j];
        if (head->owner < 0) continue;
        uint8_t *row = rows + (size_t)head->owner * 20;
        first_live_set_word(row, 0, head->first);
        first_live_set_word(row, 8, head->last);
        first_state_put32(row, 16, head->count);
    }
}

static void cli_install_names(GRef p, GRef c) {
    first_OwnerRows links = first_owner_table(p, c, T_C_linked);
    first_OwnerRows scope_table = first_owner_table(p, c, T_C_link_scopes);
    int64_t end = scope_table.len;
    for (size_t j = 0; j < core_name_count; ++j)
        if (core_ordered_names[j].symbol >= end) end = (int64_t)core_ordered_names[j].symbol + 1;
    uint8_t *linked = cli_install_size(p, c, T_C_linked, 4, links.len + core_name_count);
    uint8_t *scopes = cli_install_size(p, c, T_C_link_scopes, 4, end);
    uint8_t *hashes = cli_install_size(p, c, T_C_name_hashes, 4, end);
    memset(scopes + (size_t)scope_table.len * 4, 0xff, (size_t)(end - scope_table.len) * 4);
    memset(hashes + (size_t)scope_table.len * 4, 0, (size_t)(end - scope_table.len) * 4);
    for (size_t j = 0; j < core_name_count; ++j) {
        const CoreName *name = &core_ordered_names[j];
        first_state_put32(linked, (size_t)(links.len + j) * 4, name->symbol);
        first_state_put32(scopes, (size_t)name->symbol * 4, name->scope);
        first_state_put32(hashes, (size_t)name->symbol * 4, name->key);
    }
    uint8_t *buckets = (uint8_t *)first_owner_table(p, c, T_C_name_table).data;
    for (size_t j = 0; j < core_name_bucket_count; ++j) {
        const CoreLink *link = &core_name_buckets[j];
        first_state_put32(buckets, (size_t)link->key * 4, link->value);
    }
}

static void cli_install_specializations(GRef p, GRef c) {
    uint8_t *specs = (uint8_t *)first_owner_table(p, c, T_C_specializations).data;
    uint8_t *chains = (uint8_t *)first_owner_table(p, c, T_C_specialization_rows).data;
    uint8_t *buckets = (uint8_t *)first_owner_table(p, c, T_C_spec_hash_table).data;
    for (size_t j = 0; j < core_spec_prefix_count; ++j) {
        const CoreLink *link = &core_spec_prefix[j];
        first_live_set_word(specs + (size_t)link->key * 56, 40, link->value);
    }
    for (size_t j = 0; j < core_spec_chain_count; ++j) {
        const CoreLink *link = &core_spec_chains[j];
        first_live_set_word(chains + (size_t)link->key * 16, 0, link->head);
        first_live_set_word(chains + (size_t)link->key * 16, 8, link->value);
    }
    for (size_t j = 0; j < core_spec_bucket_count; ++j) {
        const CoreLink *link = &core_spec_buckets[j];
        first_state_put32(buckets, (size_t)link->key * 4, link->value);
    }
}

static void cli_install_types(GRef p, GRef c, DeltaProgram *program) {
    first_OwnerRows types = first_owner_table(p, c, T_P_types);
    first_OwnerRows old = first_owner_table(p, c, T_P_type_buckets);
    uint8_t *buckets = (uint8_t *)old.data;
    uint8_t *links = cli_install_size(p, c, T_P_type_links, 16, cli_type_count);
    memset(buckets, 0xff, (size_t)old.len * 16);
    uint64_t mask = (uint64_t)(old.len - 1);
    for (int64_t i = 0; i < cli_type_count; ++i) {
        const uint8_t *type = first_owner_row(types, i, 173);
        int64_t kind = first_cell64(type, 0);
        int64_t keys[] = {kind, first_cell64(type, 8), first_cell64(type, 16), first_cell64(type, 40),
                          kind == 5 ? -1 : first_cell64(type, 24)};
        uint64_t hash = UINT64_C(1469598103934665603);
        for (size_t j = 0; j < CLI_COUNT(keys); ++j) {
            hash = (hash ^ (uint64_t)keys[j]) * UINT64_C(1099511628211);
            hash ^= hash >> 29;
        }
        hash >>= 1;
        uint8_t *slot = buckets + (hash & mask) * 16;
        int64_t previous = first_cell64(slot, 8);
        if (previous < 0) first_live_set_word(slot, 0, i);
        else first_live_set_word(links + (size_t)previous * 16, 0, i);
        first_live_set_word(slot, 8, i);
        first_live_set_word(links + (size_t)i * 16, 0, -1);
        first_live_set_word(links + (size_t)i * 16, 8, (int64_t)hash);
    }
    program->P_type_indexed = cli_type_count;
}

static void cli_install_extras(GRef p, GRef c, DeltaProgram *program) {
    const CorePlan *plan = core_plan_for(T_P_node_extras);
    first_OwnerRows extras = first_owner_table(p, c, T_P_node_extras);
    first_OwnerRows direct = first_owner_table(p, c, T_P_node_extra_direct);
    first_OwnerRows hashed = first_owner_table(p, c, T_P_node_extra_slots);
    uint64_t mask = (uint64_t)(hashed.len - 1);
    for (int64_t j = plan->ordered_first; j < extras.len; ++j) {
        int32_t key = first_cell32(first_owner_row(extras, j, 32), 0);
        if (key >= 0) {
            uint8_t *out = (uint8_t *)first_owner_row(direct, key, 4);
            first_state_put32(out, 0, j + 1);
        } else {
            uint64_t hash = (uint64_t)key * UINT64_C(11400714819323198485);
            uint64_t slot = (hash ^ (hash >> 32)) & mask;
            while (first_cell32(hashed.data, slot * 4)) slot = (slot + 1) & mask;
            first_state_put32((uint8_t *)hashed.data, slot * 4, j + 1);
            program->P_node_extra_neg++;
        }
    }
}

static void cli_install_identifiers(GRef p, GRef c, DeltaProgram *program) {
    const CorePlan *plan = core_plan_for(T_P_tokens);
    first_OwnerRows index = first_owner_table(p, c, T_P_ident_table);
    first_OwnerRows tokens = first_owner_table(p, c, T_P_tokens);
    uint64_t mask = (uint64_t)(index.len - 1);
    for (int64_t j = plan->ordered_first; j < tokens.len; ++j) {
        const uint8_t *row = first_owner_row(tokens, j, 32);
        if (row[30] != 1 || first_cell32(row, 16) != j + 1) continue;
        uint64_t slot = (uint64_t)first_cell64(row, 0) & mask;
        while (first_cell32(index.data, slot * 4)) slot = (slot + 1) & mask;
        first_state_put32((uint8_t *)index.data, slot * 4, j + 1);
        program->P_ident_count++;
    }
}

static bool cli_install_check_indexes(GRef p, GRef c) {
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    const CorePlan *extras = core_plan_for(T_P_node_extras);
    const uint8_t *row = cli_core_tail(extras, core_staged);
    first_OwnerRows direct = first_owner_table(p, c, T_P_node_extra_direct);
    first_OwnerRows hashed = first_owner_table(p, c, T_P_node_extra_slots);
    first_OwnerRows ids = first_owner_table(p, c, T_P_ident_table);
    first_OwnerRows types = first_owner_table(p, c, T_P_type_buckets);
    if (ids.len < 2 * (program->P_ident_count + 99) || (ids.len & (ids.len - 1)) ||
        types.len < cli_type_count || (types.len & (types.len - 1)) ||
        !hashed.len || (hashed.len & (hashed.len - 1))) return false;
    int64_t negative = program->P_node_extra_neg;
    for (size_t j = 0; j < extras->rows; ++j, row += extras->width) {
        int32_t id = first_cell32(row, 0);
        if (id < 0) ++negative;
        else if (id >= direct.len || first_cell32(first_owner_row(direct, id, 4), 0)) return false;
    }
    return negative * 2 < hashed.len;
}

static int64_t cli_install_commit(GRef p, GRef c, int64_t target, GRef bindings, int64_t token) {
    if (!cli_install_apply || !cli_install_valid || !core_staged || !cli_staged_nodes ||
        first_cli_speculating || target != CLI_TARGET || token != 18606) return -1;
    cli_install_valid = false;
    if (!cli_install_check_indexes(p, c)) return -1;
    const CorePlan *specs = core_plan_for(T_C_specializations);
    const uint8_t *root = cli_core_tail(specs, core_staged);
    int64_t result = first_cell64(root, 8);
    const g_t153 *list = (const g_t153 *)g_address(bindings);
    if (first_cell64(root, 0) != target || list->f2 != 1 || first_cell64(root, 24) != list->f2 ||
        result < core_plan_for(T_P_symbols)->ordered_first || result >= core_plan_for(T_P_symbols)->ordered_end) return -1;
    const uint8_t *incoming = first_owner_row(first_owner_table(p, c, T_C_binding_work), list->f0, 25);
    const uint8_t *bound = cli_core_ordered_row(p, c, T_C_bindings, first_cell64(root, 16));
    if (!bound || memcmp(incoming, bound, 16) || incoming[24] != bound[24]) return -1;
    uint64_t start = first_delta_ns();
    cli_install_primary(p, c);
    cli_install_views(p, c);
    cli_install_list(p, c, T_C_effect_lists, cli_effect_heads, CLI_COUNT(cli_effect_heads), cli_effect_end);
    cli_install_list(p, c, T_C_return_root_lists, cli_return_heads, CLI_COUNT(cli_return_heads), cli_return_end);
    cli_install_names(p, c);
    cli_install_specializations(p, c);
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    cli_install_types(p, c, program);
    cli_install_extras(p, c, program);
    cli_install_identifiers(p, c, program);
    // Retain the entry effect hash. The appended effects all belong to
    // newly completed functions. Original active callers keep their keys.
    checker->C_expansion_nodes += cli_expansions;
    checker->C_flow_clock = cli_flow_end;
    checker->C_list_first = checker->C_list_other_first = checker->C_eff_fn0 = checker->C_eff_fn1 = -1;
    program->P_type_scan_stamp = 0;
    g_set_len(first_delta_ref(program, checker, T_P_type_scan_marks), 3, -1, 0, 0);
    g_set_len(first_delta_ref(program, checker, T_P_type_properties), 3, -1, 0, 0);
    g_set_len(first_delta_ref(program, checker, T_P_enum_fixed_cache), 3, -1, 0, 0);
    fprintf(stderr, "LIVE_CLI_INSTALL_COMMIT %" PRId64 " %" PRIu64 " %" PRId64 "\n",
            result, first_delta_ns() - start, cli_type_count);
    cli_core_dispose();
    free(cli_staged_nodes);
    cli_staged_nodes = NULL;
    return result;
}
