static bool direct_stage_supplied(GRef p, GRef c, int table, const BuildRows *in) {
    if (!in->data || in->end < in->first) return false;
    const OwnerRows prior = owner_table(p, c, table);
    if (in->first != prior.len && in->first != 0) return false;
    StateRows dst = direct_copy_table(p, c, table, in->width, in->end);
    if (!dst.data) return false;
    memcpy(dst.data + (size_t)in->first * in->width, in->data,
           (size_t)(in->end - in->first) * in->width);
    direct_rows[table] = dst;
    return true;
}

static bool direct_stage_lists(GRef p, GRef c, const BuildListProjection *list) {
    if (!list->patches || !direct_rows[list->table].data) return false;
    StateRows heads = direct_copy_table(p, c, list->index, 20, list->end);
    if (!heads.data) return false;
    for (int64_t i = list->first; i < list->end; ++i)
        memcpy(heads.data + (size_t)i * 20, empty_build_list, 20);
    for (size_t i = 0; i < list->count; ++i)
        memcpy(heads.data + (size_t)list->patches[i].function * 20, list->patches[i].row, 20);
    StateRows rows = direct_rows[list->table];
    memcpy(rows.data, list->base_rows, (size_t)list->rows * (size_t)rows.width);
    direct_rows[list->index] = heads;
    return true;
}

static bool direct_stage_names(GRef p, GRef c, int64_t *max) {
    DeltaTable info;
    size_t at;
    const int table = T_C_linked;
    if (!direct_packet_table(table, &info, &at) || info.width != 4) return false;
    BuildRows worker = {0};
    const int64_t cut = build_meta->cut[table];
    if (!read_build_appends(table, cut, info.count, 4, &worker)) return false;
    const OwnerRows prior = owner_table(p, c, table);
    StateRows rows = direct_copy_table(p, c, table, 4, prior.len + info.count - cut);
    if (!rows.data) {
        free(worker.data);
        return false;
    }
    const int64_t symbols = planned_ids[O_SYMBOLS].final;
    const int64_t previous = planned_ids[O_SYMBOLS].prior;
    bool ok = true;
    int64_t end = prior.len;
    for (int64_t i = cut; i < info.count; ++i) {
        int64_t id = known_build_id(O_SYMBOLS, cell32(build_append_row(&worker, i), 0));
        if (id < 0 || id >= symbols) {
            ok = false;
            break;
        }
        if (id < previous) continue;
        state_put32(rows.data, (size_t)end++ * 4, id);
        if (id > *max) *max = id;
    }
    free(worker.data);
    if (!ok) {
        free(rows.data);
        return false;
    }
    rows.len = end;
    direct_rows[table] = rows;
    return true;
}

static bool direct_indexes_staged;
static DeltaProgram direct_program;
static DeltaChecker direct_checker;

static void direct_build_indexes(GRef p, GRef c) {
    if (!direct_rows_staged) return;
    direct_program = *(const DeltaProgram *)g_address(p);
    direct_checker = *(const DeltaChecker *)g_address(c);
    bool ok = direct_stage_supplied(p, c, T_P_text, &build_text.text) &&
              direct_stage_supplied(p, c, T_P_tokens, &build_text.tokens);
    const BuildRows identifiers = {(uint8_t *)build_text.identifiers, 0,
                                    (int64_t)build_text.capacity, 4};
    ok &= direct_stage_supplied(p, c, T_P_ident_table, &identifiers);
    direct_program.P_ident_count = build_text.count;
    for (size_t i = 0; i < DELTA_COUNT(plain_projection); ++i) {
        if (plain_projection[i].domain == O_BINDING_WORK) continue;
        ok &= direct_stage_supplied(p, c, plain_projection[i].table, &plain_staged[i]);
    }
    ok &= direct_stage_lists(p, c, &projected_lists[0]);
    ok &= direct_stage_lists(p, c, &projected_lists[1]);
    ok &= direct_stage_supplied(p, c, T_C_root_nodes, &projected_root_indexes[0]);
    ok &= direct_stage_supplied(p, c, T_C_root_symbols, &projected_root_indexes[1]);
    int64_t max = owner_table(p, c, T_C_link_scopes).len - 1;
    ok &= direct_stage_names(p, c, &max);
    if (!ok || !direct_rows[T_P_types].data || !direct_rows[T_P_symbols].data ||
        !direct_rows[T_P_node_extras].data || !direct_rows[T_P_nodes].data) {
        fputs("LIVE_DIRECT_INDEX_REJECT input\n", stderr);
        return;
    }

    int64_t indexed = direct_program.P_type_indexed;
    DeltaProgram worker;
    memcpy(&worker, (const uint8_t *)build_packet + sizeof *build_packet, sizeof worker);
    for (int64_t i = planned_ids[O_TYPES].cut; i < worker.P_type_indexed; ++i) {
        int64_t id = known_build_id(O_TYPES, i);
        if (id < 0) return;
        if (id >= indexed) indexed = id + 1;
    }

    install_mode = 1;
    fast_state = false;
    state_begin(p, c);
    memcpy(state.rows, direct_rows, sizeof direct_rows);
    state_rebuild_name_index(state.rows[T_C_linked], max, state.before[T_C_linked].len);
    state_rebuild_type_index(&direct_program, indexed);
    StateRows specs = state.rows[T_C_specializations];
    int64_t first = state.before[T_C_specializations].len;
    for (int64_t i = first; i < specs.len; ++i) {
        uint8_t *spec = state_row(T_C_specializations, i, 56);
        int32_t kind = cell32(state_row(T_P_nodes, cell64(spec, 0), 64), 16);
        live_set_word(spec, 32, (int64_t)state_binding_hash(spec, false, kind != 5 && kind != 7));
    }
    state_rebuild_spec_index();
    state_extra_index(&direct_program);
    state_effect_index(&direct_checker);
    memcpy(direct_rows, state.rows, sizeof direct_rows);
    memset(&state, 0, sizeof state);
    install_mode = 0;
    direct_indexes_staged = true;
    fputs("LIVE_DIRECT_INDEX_STAGED\n", stderr);
}
