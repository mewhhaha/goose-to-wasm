static DeltaProgram state_program;
static DeltaChecker state_checker;

static void state_begin(GRef p, GRef c) {
    if (!install_mode) return;
    state.p = p;
    state.c = c;
    for (int table = 0; table < DELTA_TABLES; table++)
        state.before[table] = owner_table(p, c, table);
    if (install_mode == 1) {
        memcpy(&state_program, g_address(p), sizeof state_program);
        memcpy(&state_checker, g_address(c), sizeof state_checker);
    }
}

static void state_before_nodes(void) {
    if (!install_mode) return;
    uint64_t start = delta_ns();
    state_complete_maps();
    uint64_t mapped = delta_ns();
    state_edges();
    fprintf(stderr, "LIVE_STATE_MAP %" PRIu64 " %" PRIu64 " %zu\n",
            mapped - start, delta_ns() - mapped, state.reused_edges);
}

static void state_project(void) {
    if (!install_mode) return;
    uint64_t start = delta_ns();
    DeltaProgram worker_p = native_shared->p;
    DeltaChecker worker_c = native_shared->c;
    /* The installed fields use fresh table addresses from the coordinator.
       A packet supplies scalar changes only for the fields handled here. */
#define P(field) worker_p.P_##field = sparse_p.P_##field
#define C(field) worker_c.C_##field = sparse_c.C_##field
    P(node_extra_neg); P(type_indexed); P(type_scan_stamp); P(ident_count);
    C(effect_table_used); C(flow_clock); C(expansion_nodes); C(format_symbol_scan);
    C(list_first); C(list_item); C(list_index); C(list_other_first); C(list_other_item); C(list_other_index);
    C(eff_fn0); C(eff_fn1); C(eff_root0); C(eff_root1); C(eff_kind0); C(eff_kind1);
#undef C
#undef P
    SPARSE_REQUIRE(!memcmp(&worker_p, &sparse_p, sizeof worker_p) &&
                   !memcmp(&worker_c, &sparse_c, sizeof worker_c));

    DeltaProgram *p = install_mode == 2 ? (DeltaProgram *)g_address(state.p) : &state_program;
    DeltaChecker *c = install_mode == 2 ? (DeltaChecker *)g_address(state.c) : &state_checker;
    state.rows[T_P_nodes] = (StateRows){(uint8_t *)live_projected, live_projected_len, 64};
    state_text();
    state_merge_plain(T_P_tokens, O_TOKENS);
    state_token_intern(p);
    state_token_columns();
    const struct {int table, domain;} domains[] = {
        {T_P_types, O_TYPES}, {T_P_symbols, O_SYMBOLS}, {T_C_scopes, O_SCOPES},
        {T_P_node_extras, O_EXTRAS}, {T_C_variables, O_VARIABLES}, {T_C_roots, O_ROOTS},
        {T_C_return_roots, O_RETURNS}, {T_C_effects, O_EFFECTS}, {T_C_environments, O_ENVS},
        {T_C_need_frames, O_FRAMES}, {T_C_operation_functions, O_OPERATIONS},
        {T_C_specializations, O_SPECS}, {T_C_bindings, O_BINDINGS},
        {T_P_builtin_symbols, -1}, {T_C_variable_lookup, -1}, {T_C_root_nodes, -1},
        {T_C_root_symbols, -1}, {T_C_syntax_lookup, -1}, {T_C_reparse_body_tok, -1},
        {T_C_node_nonnegative, -1}, {T_C_environment_heads, -1}, {T_C_backedges, -1},
        {T_C_effect_lists, -1}, {T_C_return_root_lists, -1},
    };
    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++)
        state_merge_plain(domains[i].table, domains[i].domain);
    state_syntax();
    state_scope_count();
    uint64_t rows = delta_ns();
    state_name_index();
    state_type_index(p);
    state_spec_index();
    state_extra_index(p);
    state_effect_index(c);
    if (install_mode == 2) {
        state_size(T_P_type_scan_marks, state.before[T_P_type_scan_marks].width, 0);
        state_size(T_P_type_properties, state.before[T_P_type_properties].width, 0);
        state_size(T_P_enum_fixed_cache, state.before[T_P_enum_fixed_cache].width, 0);
    }
    c->C_flow_clock = state.final[O_FLOW] - 1;
    c->C_expansion_nodes += native_shared->c.C_expansion_nodes - sparse_c.C_expansion_nodes;
    c->C_list_first = c->C_list_other_first = c->C_eff_fn0 = c->C_eff_fn1 = -1;
    p->P_type_scan_stamp = 0;
    fprintf(stderr, "LIVE_STATE_PROJECT %" PRIu64 " %" PRIu64 "\n", rows - start, delta_ns() - rows);
}

static void state_verify(GRef p, GRef c) {
    if (install_mode != 1) return;
    size_t exact = 0, differing = 0;
    uint64_t start = delta_ns();
    for (int table = 0; table < DELTA_TABLES; table++) {
        StateRows trial = state.rows[table];
        if (!trial.data || table == T_P_nodes || table == T_C_effect_table) continue;
        OwnerRows serial = owner_table(p, c, table);
        if (trial.len != serial.len || (trial.len && trial.width != serial.width)) {
            fprintf(stderr, "LIVE_STATE_LENGTH %d %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    table, trial.len, serial.len, trial.width, serial.width);
            differing++;
        } else if (trial.len && memcmp(trial.data, serial.data, (size_t)trial.len * (size_t)trial.width)) {
            size_t rows = 0;
            for (int64_t i = 0; i < trial.len; i++) {
                size_t at = (size_t)i * (size_t)trial.width;
                if (memcmp(trial.data + at, serial.data + at, (size_t)trial.width) && rows++ < 6) {
                    fprintf(stderr, "LIVE_STATE_ROW %d %" PRId64, table, i);
                    for (int64_t j = 0; j < trial.width; j++)
                        if (trial.data[at + j] != serial.data[at + j])
                            fprintf(stderr, " %" PRId64 ":%u:%u", j, trial.data[at + j], serial.data[at + j]);
                    fputc('\n', stderr);
                }
            }
            fprintf(stderr, "LIVE_STATE_DIFF %d %zu\n", table, rows);
            differing++;
        } else exact++;
        free(trial.data);
    }
    const DeltaProgram *s = (const DeltaProgram *)g_address(p);
    const DeltaChecker *t = (const DeltaChecker *)g_address(c);
    if (s->P_ident_count != state_program.P_ident_count || s->P_type_indexed != state_program.P_type_indexed ||
        s->P_node_extra_neg != state_program.P_node_extra_neg || t->C_flow_clock != state_checker.C_flow_clock ||
        t->C_expansion_nodes != state_checker.C_expansion_nodes) {
        fprintf(stderr, "LIVE_STATE_SCALAR %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
            s->P_ident_count - state_program.P_ident_count, s->P_type_indexed - state_program.P_type_indexed,
            s->P_node_extra_neg - state_program.P_node_extra_neg, t->C_flow_clock - state_checker.C_flow_clock,
            t->C_expansion_nodes - state_checker.C_expansion_nodes);
        differing++;
    }
    fprintf(stderr, "LIVE_STATE_VERIFIED %zu %zu %" PRIu64 "\n", exact, differing, delta_ns() - start);
    SPARSE_REQUIRE(!differing || getenv("GOOSE_NATIVE_STATE_DIAGNOSTICS") != NULL);
}
