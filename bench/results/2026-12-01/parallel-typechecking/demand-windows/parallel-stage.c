static bool direct_parallel_stage(GRef p) {
    return getenv("GOOSE_NATIVE_DIRECT_PARALLEL_STAGE") &&
           ((const DeltaProgram *)g_address(p))->P_jobs >= 4;
}

typedef struct {
    GRef p, c;
    const int (*tables)[2];
    size_t count;
    bool ok;
} DirectStage;

static void *direct_stage_job(void *input) {
    DirectStage *stage = input;
    stage->ok = true;
    for (size_t i = 0; i < stage->count; ++i) {
        const int table = stage->tables[i][0], domain = stage->tables[i][1];
        if (direct_stage_table(stage->p, stage->c, table, domain, NULL)) continue;
        stage->ok = false;
        fprintf(stderr, "LIVE_DIRECT_TABLE_REJECT %d\n", table);
    }
    return NULL;
}

static bool direct_stage_extra(GRef p, GRef c) {
    static const int syntax[][2] = {
        {T_C_syntax_nodes, O_SYNTAX}, {T_C_syntax_lookup, -1}, {T_C_node_nonnegative, -1},
    };
    static const int scopes[][2] = {
        {T_P_node_extras, O_EXTRAS}, {T_P_builtin_symbols, -1}, {T_C_scopes, O_SCOPES},
        {T_C_variables, O_VARIABLES}, {T_C_environments, O_ENVS}, {T_C_variable_lookup, -1},
        {T_C_environment_heads, -1}, {T_C_reparse_body_tok, -1}, {T_C_backedges, -1},
        {T_C_render_hooks, -1},
    };
    DirectStage a = {p, c, syntax, DELTA_COUNT(syntax), false};
    DirectStage b = {p, c, scopes, DELTA_COUNT(scopes), false};
    pthread_t helper;
    const bool started = direct_parallel_stage(p) &&
                         pthread_create(&helper, NULL, direct_stage_job, &a) == 0;
    direct_stage_job(&b);
    if (started) SPARSE_REQUIRE(pthread_join(helper, NULL) == 0);
    else direct_stage_job(&a);
    if (started) fputs("LIVE_DIRECT_PARALLEL_ROWS\n", stderr);
    return a.ok && b.ok;
}

/* Independent indexes */
static void *direct_spec_job(void *unused) {
    (void)unused;
    StateRows specs = state.rows[T_C_specializations];
    int64_t first = state.before[T_C_specializations].len;
    for (int64_t i = first; i < specs.len; ++i) {
        uint8_t *spec = state_row(T_C_specializations, i, 56);
        int32_t kind = cell32(state_row(T_P_nodes, cell64(spec, 0), 64), 16);
        live_set_word(spec, 32, (int64_t)state_binding_hash(spec, false, kind != 5 && kind != 7));
    }
    state_rebuild_spec_index();
    return NULL;
}

static void *direct_effect_job(void *unused) {
    (void)unused;
    state_effect_index(&direct_checker);
    return NULL;
}

static void direct_rebuild_indexes(GRef p, int64_t max, int64_t indexed) {
    const bool parallel = direct_parallel_stage(p);
    pthread_t spec, effects;
    const bool spec_started = parallel && pthread_create(&spec, NULL, direct_spec_job, NULL) == 0;
    const bool effect_started = parallel && pthread_create(&effects, NULL, direct_effect_job, NULL) == 0;
    state_rebuild_name_index(state.rows[T_C_linked], max, state.before[T_C_linked].len);
    state_rebuild_type_index(&direct_program, indexed);
    state_extra_index(&direct_program);
    if (spec_started) SPARSE_REQUIRE(pthread_join(spec, NULL) == 0);
    else direct_spec_job(NULL);
    if (effect_started) SPARSE_REQUIRE(pthread_join(effects, NULL) == 0);
    else direct_effect_job(NULL);
    if (spec_started || effect_started)
        fprintf(stderr, "LIVE_DIRECT_PARALLEL_INDEXES %d\n", (int)spec_started + (int)effect_started);
}
