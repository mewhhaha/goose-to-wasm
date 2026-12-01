static bool direct_active_scratch(GRef p, GRef c, uint64_t signatures[4]) {
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    const int tables[] = {T_P_instantiation_stack, T_C_checking, T_C_loop_stack, T_C_narrowed_variables};
    const int64_t lengths[] = {program->P_instantiation_depth, checker->C_checking_count,
                                checker->C_loop_count, checker->C_narrowed_count};
    for (size_t i = 0; i < DELTA_COUNT(tables); ++i) {
        OwnerRows rows = owner_table(p, c, tables[i]);
        if (lengths[i] < 0 || lengths[i] > rows.len) return false;
        uint64_t h = (uint64_t)lengths[i];
        for (size_t j = 0; j < (size_t)lengths[i] * (size_t)rows.width; ++j)
            h = (h ^ rows.data[j]) * UINT64_C(1099511628211);
        signatures[i] = h;
    }
    return true;
}

static void direct_worker_before(GRef p, GRef c) {
    build_meta->launch_program = *(const DeltaProgram *)g_address(p);
    build_meta->launch_checker = *(const DeltaChecker *)g_address(c);
    build_meta->launch_expansion = build_meta->launch_checker.C_expansion_nodes;
    build_meta->install_ready = direct_active_scratch(p, c, build_meta->active_scratch);
}

static void direct_worker_after(GRef p, GRef c) {
    uint64_t signatures[4] = {0};
    DeltaProgram before = build_meta->launch_program;
    DeltaChecker previous = build_meta->launch_checker;
    const DeltaProgram *after = (const DeltaProgram *)g_address(p);
    const DeltaChecker *next = (const DeltaChecker *)g_address(c);
#define P(field) before.P_##field = after->P_##field
#define C(field) previous.C_##field = next->C_##field
    P(node_extra_neg); P(type_indexed); P(type_scan_stamp); P(ident_count);
    C(effect_table_used); C(flow_clock); C(expansion_nodes);
    C(list_first); C(list_item); C(list_index); C(list_other_first); C(list_other_item); C(list_other_index);
    C(eff_fn0); C(eff_fn1); C(eff_root0); C(eff_root1); C(eff_kind0); C(eff_kind1);
#undef C
#undef P
    const bool program_same = !memcmp(&before, after, sizeof before);
    const bool checker_same = !memcmp(&previous, next, sizeof previous);
    const bool scratch_same = direct_active_scratch(p, c, signatures) &&
                              !memcmp(signatures, build_meta->active_scratch, sizeof signatures);
    build_meta->install_ready &= program_same && checker_same && scratch_same;
    fprintf(stderr, "LIVE_DIRECT_WORKER_GUARD %d %d %d\n", program_same, checker_same, scratch_same);
}

static bool direct_expansion_count(GRef p, GRef c, int64_t *result) {
    const DeltaProgram *program = (const DeltaProgram *)g_address(p);
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    DeltaChecker worker;
    memcpy(&worker, (const uint8_t *)build_packet + sizeof *build_packet + sizeof(DeltaProgram),
           sizeof worker);
    const OwnedTape *tape = &build_journal->branch, *prior = &build_journal->intervening;
    const int64_t launch = build_meta->launch_expansion;
    const int64_t worker_delta = worker.C_expansion_nodes - launch;
    const int64_t prior_delta = checker->C_expansion_nodes - launch;
    if (worker_delta < 0 || prior_delta < 0 ||
        tape->expansion_count != (size_t)worker_delta || prior->expansion_count != (size_t)prior_delta) {
        fprintf(stderr, "LIVE_DIRECT_EXPANSION_UNBALANCED %" PRId64 " %zu %" PRId64 " %zu\n",
                worker_delta, tape->expansion_count, prior_delta, prior->expansion_count);
        return false;
    }
    int64_t added = worker_delta;
    for (size_t i = 0; i < tape->expansion_count; ++i) {
        const int64_t id = known_build_id(O_NODES, tape->expansion_clones[i]);
        if (id < 0) return false;
        if (expansion_charged(prior, id)) --added;
    }
    if (checker->C_expansion_nodes > program->P_expansion_limit ||
        added > program->P_expansion_limit - checker->C_expansion_nodes) return false;
    *result = checker->C_expansion_nodes + added;
    fprintf(stderr, "LIVE_DIRECT_EXPANSION %" PRId64 " %" PRId64 "\n", added, *result);
    return true;
}

static bool direct_interval_prefix_unchanged(const DeltaTable *info, size_t at) {
    if (!info->ranges) return true;
    if (build_packet->size - at < sizeof(DeltaRange)) return false;
    DeltaRange first;
    memcpy(&first, (const uint8_t *)build_packet + at, sizeof first);
    return first.offset >= (uint64_t)build_meta->cut[T_C_interval_work] * (uint64_t)info->width;
}

static bool direct_covered_tables(GRef p, GRef c) {
    for (int table = 0; table < DELTA_TABLES; ++table) {
        if (direct_rows[table].data) continue;
        DeltaTable info;
        size_t at;
        if (!direct_packet_table(table, &info, &at)) return false;
        if (!info.ranges && !info.shared_tail && info.count == build_meta->cut[table]) continue;
        switch (table) {
        case T_P_type_properties: case T_P_type_scan_marks: case T_P_enum_fixed_cache:
        case T_P_instantiation_stack: case T_C_checking: case T_C_loop_stack:
        case T_C_narrowed_variables:
            continue;
        case T_C_interval_work:
            if (direct_interval_prefix_unchanged(&info, at)) continue;
            break;
        default:
            break;
        }
        fprintf(stderr, "LIVE_DIRECT_INSTALL_UNCOVERED %d %" PRId64 " %" PRIu64 " %" PRIu64 "\n",
                table, info.count, info.ranges, info.shared_tail);
        return false;
    }
    return !owner_table(p, c, T_C_needs).len;
}

static bool install_direct_rows(GRef p, GRef c, int64_t target) {
    if (!direct_rows_complete || !direct_indexes_staged || !direct_edges_ready ||
        !direct_roots_ready || !build_meta->install_ready) {
        fprintf(stderr, "LIVE_DIRECT_INSTALL_REJECT %d %d %d %d %d\n", direct_rows_complete,
                direct_indexes_staged, direct_edges_ready, direct_roots_ready, build_meta && build_meta->install_ready);
        return false;
    }
    if (!direct_covered_tables(p, c)) return false;
    const StateRows nodes = direct_rows[T_P_nodes];
    if (target < 0 || target >= nodes.len ||
        !(cell64(nodes.data + (size_t)target * 64, 8) & 256)) return false;
    int64_t expansion;
    if (!direct_expansion_count(p, c, &expansion)) return false;
    const uint64_t start = delta_ns();
    for (int table = 0; table < DELTA_TABLES; ++table) {
        const StateRows rows = direct_rows[table];
        if (!rows.data) continue;
        GRef ref = delta_ref(g_address(p), g_address(c), table);
        const int64_t prior = owner_table(p, c, table).len;
        if (rows.len > prior) g_reserve(ref, 3, -1, 0, rows.width, rows.len);
        if (rows.len != prior) g_set_len(ref, 3, -1, 0, rows.len);
        if (rows.len)
            memcpy((void *)owner_table(p, c, table).data, rows.data,
                   (size_t)rows.len * (size_t)rows.width);
    }
    const int reset[] = {T_P_type_properties, T_P_type_scan_marks, T_P_enum_fixed_cache};
    for (size_t i = 0; i < DELTA_COUNT(reset); ++i)
        g_set_len(delta_ref(g_address(p), g_address(c), reset[i]), 3, -1, 0, 0);
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    program->P_ident_count = direct_program.P_ident_count;
    program->P_node_extra_neg = direct_program.P_node_extra_neg;
    program->P_type_indexed = direct_program.P_type_indexed;
    program->P_type_scan_stamp = 0;
    checker->C_effect_table_used = direct_checker.C_effect_table_used;
    checker->C_flow_clock = planned_ids[O_FLOW].final - 1;
    checker->C_expansion_nodes = expansion;
    checker->C_list_first = checker->C_list_other_first = checker->C_eff_fn0 = checker->C_eff_fn1 = -1;
    fprintf(stderr, "LIVE_DIRECT_INSTALLED %" PRId64 " %" PRIu64 "\n", target, delta_ns() - start);
    return true;
}
