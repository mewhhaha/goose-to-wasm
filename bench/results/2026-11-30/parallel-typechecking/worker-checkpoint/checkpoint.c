static void checkpoint_schedule(GRef p) {
    const char *root = getenv("GOOSE_NATIVE_CHECKPOINT_ROOT");
    if (!root) return;
    char *end;
    int64_t id = strtoll(root, &end, 10);
    SPARSE_REQUIRE(end != root && !*end && id >= 0 && native_shared == NULL &&
                   getenv("GOOSE_NATIVE_OWNERSHIP") && getenv("GOOSE_NATIVE_PUBLICATION"));
    const DeltaProgram *p_state = (const DeltaProgram *)g_address(p);
    SPARSE_REQUIRE(id < look_len(p_state->f4) && id != look_state.callee);
    g_t17 n = look_node((DeltaProgram *)p_state, id);
    SPARSE_REQUIRE(n.f2 == 3 && (n.f1 & 384) == 0 && n.f8 >= 0);
    checkpoint_root = id;
    checkpoint_stop = look_state.callee;
    brief_look = true;
}

static void publish_checkpoint(void) {
    /* The stopped worker owned the private compiler state up to this
       group. No later writes can race a reader of the published rows. */
    DeltaProgram *p = (DeltaProgram *)g_address(checkpoint_program);
    DeltaChecker *c = (DeltaChecker *)g_address(checkpoint_checker);
    const g_t17 n = look_node(p, checkpoint_stop);
    SPARSE_REQUIRE(owned && owned_side == WORKER && native_shared && (n.f1 & 256));

    LookWork *work = look_state.result;
    work->ended = delta_ns();
    work->flag_bits = n.f1;
    look_lengths(p, c, work->growth);
    for (int i = 0; i < LOOK_COLS; ++i) work->growth[i] -= work->before[i];
    fprintf(stderr, "LIVE_CHECKPOINT %" PRId64 " %" PRId64 " %" PRIu64 "\n",
            checkpoint_root, checkpoint_stop, work->ended - work->began);
    native_finish(checkpoint_program, checkpoint_checker);
    native_owner_finish(checkpoint_program, checkpoint_checker, WORKER);
    _exit(0);
}
