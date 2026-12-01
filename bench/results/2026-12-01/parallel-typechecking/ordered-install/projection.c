static bool direct_rows_staged;
static StateRows direct_rows[DELTA_TABLES];

static bool direct_i32(uint8_t *row, size_t off, int domain) {
    const int32_t raw = cell32(row, off);
    const int64_t id = known_build_id(domain, raw);
    if ((raw >= 0 && id < 0) || id > INT32_MAX) return false;
    state_put32(row, off, id);
    return true;
}

static const uint8_t *direct_token(GRef p, GRef c, int64_t token) {
    return staged_token(owner_table(p, c, T_P_tokens), &build_text.tokens, token);
}

/* CheckScope keeps small-scope hashes alongside its symbol IDs. Get the
   canonical hash and intern ID from the token projection. Ordinary parsing
   tokens belong to the common immutable prefix. */
static bool direct_scope_names(GRef p, GRef c, uint8_t *row,
                               const BuildRows *worker_symbols, const BuildRows *worker_tokens) {
    const OwnerRows prior_symbols = owner_table(p, c, T_P_symbols);
    const OwnerRows prior_tokens = owner_table(p, c, T_P_tokens);
    for (int j = 0; j < 4; ++j) {
        const size_t slot = 62 + j * 4, hash_slot = slot + 16;
        const int64_t local = cell32(row, slot);
        if (local < 0) continue;
        const uint8_t *symbol = local < worker_symbols->first ?
            owner_row(prior_symbols, local, 112) : build_append_row(worker_symbols, local);
        if (!symbol) return false;
        const int64_t token_id = cell64(symbol, 0);
        const uint8_t *token = token_id < worker_tokens->first ?
            owner_row(prior_tokens, token_id, 32) : build_append_row(worker_tokens, token_id);
        if (!token || !direct_i32(row, slot, O_SYMBOLS)) return false;
        if (token[30] != BUILD_IDENT || cell32(token, 16) <= 0) continue;
        const uint8_t *moved = direct_token(p, c, known_build_id(O_TOKENS, token_id));
        if (!moved) return false;
        const int32_t hash = cell32(row, hash_slot);
        if (hash == cell64(token, 0)) state_put32(row, hash_slot, cell64(moved, 0));
        else if (hash == -cell32(token, 16)) state_put32(row, hash_slot, -cell32(moved, 16));
        else if (token_id >= worker_tokens->first) return false;
    }
    return true;
}

static BuildRows direct_raw_symbols, direct_raw_tokens;

static bool direct_relocate(GRef p, GRef c, int table, uint8_t *row) {
    if (table == T_P_types) return build_type_key(row);
    if (table == T_P_symbols) return build_symbol_key(row);
    if (table == T_C_scopes &&
        !direct_scope_names(p, c, row, &direct_raw_symbols, &direct_raw_tokens)) return false;
    if (table == T_C_scopes) {
        static const BuildRef refs[] = {
            {0, O_SCOPES}, {8, O_NODES}, {24, O_NODES}, {32, O_SCOPES}, {40, O_VARIABLES},
        };
        return cell64(row, 48) < 0 && build_rebase_words(row, refs, DELTA_COUNT(refs));
    }
    if (table == T_C_syntax_nodes) {
        LiveNode node;
        memcpy(&node, row, sizeof node);
        return translate_projected_node(row, live_node_tags(&node));
    }
    state_projection_id = resolve_plain_projection_id;
    unresolved_relocation = false;
    state_relocate(table, row);
    state_projection_id = NULL;
    return !unresolved_relocation;
}

static void direct_discard_table(int table) {
    free(direct_rows[table].data);
    direct_rows[table] = (StateRows){0};
}

static StateRows direct_copy_table(GRef p, GRef c, int table, size_t width, int64_t end) {
    const OwnerRows prior = owner_table(p, c, table);
    if (end < prior.len || (prior.len && prior.width != (int64_t)width) ||
        (uint64_t)end > (SIZE_MAX - 1) / width)
        return (StateRows){0};
    uint8_t *all = malloc((size_t)end * width + 1);
    SPARSE_REQUIRE(all);
    if (prior.len) memcpy(all, prior.data, (size_t)prior.len * width);
    return (StateRows){all, end, (int64_t)width};
}

/* The staged extent follows the largest relocated indexed slot, including
   the default suffix. Entries allocated by another coordinator frame
   already have their values in the coordinator's table. */
static bool direct_stage_table(GRef p, GRef c, int table, int domain, BuildRows *supplied) {
    DeltaTable info;
    size_t packet_offset;
    if (!direct_packet_table(table, &info, &packet_offset)) return false;
    const OwnerRows prior = owner_table(p, c, table);
    const int64_t first = build_meta->cut[table];
    const int axis = indexed_by(table);
    const size_t width = (size_t)(info.width ? info.width : prior.width);
    if (first < 0 || info.count < first || !width) return !first && !prior.len && !info.count;
    int64_t end = domain < 0 ? prior.len : planned_ids[domain].final;
    if (domain < 0 && axis < 0 && info.count > end) end = info.count;
    if (axis >= 0) {
        if (first > end) return false;
        for (int64_t i = first; i < info.count; ++i) {
            const int64_t id = known_build_id(axis, i);
            if (id < 0) return false;
            if (id >= end) end = id + 1;
        }
    }
    StateRows out = direct_copy_table(p, c, table, width, end);
    if (!out.data) return false;
    direct_rows[table] = out;
    if (supplied) {
        if (!supplied->data || supplied->first != prior.len || supplied->end != end ||
            supplied->width != width) goto reject;
        memcpy(out.data + (size_t)prior.len * width, supplied->data,
               (size_t)(end - prior.len) * width);
        return true;
    }
    BuildRows worker = {0};
    if (!read_build_appends(table, first, info.count, width, &worker)) goto reject;
    if (axis >= 0 || table == T_P_builtin_symbols) {
        uint8_t empty[256];
        state_default(table, empty, width);
        for (int64_t i = prior.len; i < end; ++i)
            memcpy(out.data + (size_t)i * width, empty, width);
    }
    int64_t next = prior.len;
    for (int64_t i = first; i < info.count; ++i) {
        const int map = domain >= 0 ? domain : axis;
        const int64_t id = map >= 0 ? known_build_id(map, i) : i;
        if (id < 0 || id >= end) goto reject_worker;
        if (id < prior.len) continue;
        if (axis < 0 && next++ != id) goto reject_worker;
        uint8_t *into = out.data + (size_t)id * width;
        memcpy(into, build_append_row(&worker, i), width);
        if (!direct_relocate(p, c, table, into)) goto reject_worker;
    }
    if (axis < 0 && next != end) goto reject_worker;
    free(worker.data);
    return true;
reject_worker:
    free(worker.data);
reject:
    direct_discard_table(table);
    return false;
}

static bool direct_apply_prefix(GRef p, GRef c) {
    size_t changes[DELTA_TABLES] = {0}, rejects[DELTA_TABLES] = {0};
    size_t at = 0;
    while (at < build_meta->prefix_bytes) {
        DirectPrefixRecord record;
        if (build_meta->prefix_bytes - at < sizeof record) return false;
        memcpy(&record, build_meta->prefix_data + at, sizeof record);
        at += sizeof record;
        const int table = record.table;
        const size_t width = record.width;
        if (table >= DELTA_TABLES || width > 256 || !width ||
            build_meta->prefix_bytes - at < 2 * width) return false;
        const uint8_t *old = build_meta->prefix_data + at;
        const uint8_t *worker = old + width;
        at += 2 * width;
        StateRows rows = direct_rows[table];
        if (!rows.data) continue;
        const int64_t id = record.id;
        if (rows.width != (int64_t)width || id >= rows.len) return false;
        uint8_t *into = rows.data + (size_t)id * width;
        uint8_t later[256];
        memcpy(later, worker, width);
        if (!direct_relocate(p, c, table, later)) {
            ++rejects[table];
            continue;
        }
        for (size_t off = 0; off < width;) {
            const size_t bytes = state_field_width(table, off, width);
            if (bytes > width - off) return false;
            if (memcmp(old + off, worker + off, bytes) &&
                !rebuilt_field(table, (uint32_t)id, off)) {
                if (!memcmp(into + off, old + off, bytes)) {
                    memcpy(into + off, later + off, bytes);
                    ++changes[table];
                } else if (memcmp(into + off, later + off, bytes)) {
                    if (rejects[table] < 4)
                        fprintf(stderr, "LIVE_DIRECT_PREFIX_CONFLICT %d %" PRId64 " %zu\n", table, id, off);
                    ++rejects[table];
                }
            }
            off += bytes;
        }
    }
    bool complete = true;
    for (int table = 0; table < DELTA_TABLES; ++table) {
        if (changes[table] || rejects[table])
            fprintf(stderr, "LIVE_DIRECT_PREFIX_STAGE %d %zu %zu\n", table, changes[table], rejects[table]);
        complete &= rejects[table] == 0;
    }
    return complete;
}

static void prepare_direct_rows(GRef p, GRef c) {
    if (!build_meta->prefix_record || build_meta->prefix_overflow || !build_text.identifiers) {
        fputs("LIVE_DIRECT_PREFIX_UNAVAILABLE\n", stderr);
        return;
    }
    const BuildAllocationMap *sym = &planned_ids[O_SYMBOLS], *tok = &planned_ids[O_TOKENS];
    if (!read_build_appends(T_P_symbols, sym->cut, sym->end, 112, &direct_raw_symbols) ||
        !read_build_appends(T_P_tokens, tok->cut, tok->end, 32, &direct_raw_tokens)) return;
    publish_nodes = owner_table(p, c, T_P_nodes);
    publish_types = owner_table(p, c, T_P_types);
    for (size_t i = 0; i < DELTA_COUNT(build_projection); ++i) {
        if (!direct_stage_table(p, c, build_projection[i].table, build_projection[i].domain, &projected[i]))
            fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\n", build_projection[i].table);
    }
    static const int extra[][2] = {
        {T_P_node_extras, O_EXTRAS}, {T_P_builtin_symbols, -1}, {T_C_scopes, O_SCOPES},
        {T_C_variables, O_VARIABLES}, {T_C_environments, O_ENVS}, {T_C_variable_lookup, -1},
        {T_C_environment_heads, -1}, {T_C_syntax_nodes, O_SYNTAX},
        {T_C_syntax_lookup, -1}, {T_C_reparse_body_tok, -1},
        {T_C_node_nonnegative, -1}, {T_C_backedges, -1},
    };
    for (size_t i = 0; i < DELTA_COUNT(extra); ++i)
        if (!direct_stage_table(p, c, extra[i][0], extra[i][1], NULL))
            fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\n", extra[i][0]);
    if (direct_rows[T_P_nodes].data)
        for (size_t i = 0; i < staged_patch_count; ++i)
            memcpy(direct_rows[T_P_nodes].data + (size_t)staged_patches[i].id * 64,
                   &staged_patches[i].merged, 64);
    if (direct_rows[T_C_scopes].data) {
        uint8_t *root = direct_rows[T_C_scopes].data;
        const BuildRows *symbols = &projected[2];
        int64_t count = cell32(root, 56);
        for (int64_t i = symbols->first; i < symbols->end; ++i)
            count += cell64(build_append_row(symbols, i), 24) == 0;
        state_put32(root, 56, count);
    }
    const bool prefix = direct_apply_prefix(p, c);
    free(direct_raw_symbols.data);
    free(direct_raw_tokens.data);
    direct_raw_symbols = direct_raw_tokens = (BuildRows){0};
    fprintf(stderr, "LIVE_DIRECT_PREFIX_PREPARED %d %zu\n", prefix, build_meta->prefix_bytes);
    direct_rows_staged = true;
}

static void compare_direct_rows(GRef p, GRef c) {
    for (int table = 0; table < DELTA_TABLES; ++table) {
        StateRows trial = direct_rows[table];
        if (!trial.data) continue;
        OwnerRows current = owner_table(p, c, table);
        const int64_t common = current.len < trial.len ? current.len : trial.len;
        SPARSE_REQUIRE(!common || current.width == trial.width);
        size_t changed = 0, field[256] = {0};
        for (int64_t i = 0; i < common; ++i) {
            const uint8_t *a = trial.data + (size_t)i * (size_t)trial.width;
            const uint8_t *b = owner_row(current, i, trial.width);
            if (!memcmp(a, b, (size_t)trial.width)) continue;
            if (++changed <= 2)
                fprintf(stderr, "LIVE_DIRECT_TABLE_ROW %d %" PRId64 "\n", table, i);
            for (int64_t j = 0; j < trial.width; ++j) field[j] += a[j] != b[j];
        }
        fprintf(stderr, "LIVE_DIRECT_TABLE_COMPARE %d %" PRId64 " %" PRId64 " %zu\n",
                table, trial.len, current.len, changed);
        if (changed) {
            fprintf(stderr, "LIVE_DIRECT_TABLE_FIELDS %d", table);
            for (int64_t j = 0; j < trial.width; ++j)
                if (field[j]) fprintf(stderr, " %" PRId64 ":%zu", j, field[j]);
            fputc('\n', stderr);
        }
        direct_discard_table(table);
    }
    direct_rows_staged = false;
}
