/* Both later workers hold ordinary checker state plus their just-sealed
 * results. Any further writes must leave the published append bytes alone. */
static bool cli_pair_selected(bool is_prepare) {
    return first_cli_option() == (is_prepare ? CLI_PREPARE : CLI_COMPLETE);
}

static bool cli_pair_defer(pid_t worker, bool is_prepare) {
    if (install_mode != 2 || !cli_pair_selected(is_prepare)) return false;
    SPARSE_REQUIRE(worker > 0 && !first_cli_pending);
    first_cli_pending = worker;
    fprintf(stderr, "LIVE_CLI_DEFERRED %" PRIu64 "\n", first_delta_ns());
    return true;
}

static bool cli_pair_private_appends(GRef p, GRef c) {
    for (size_t i = 0; i < append_table_count; ++i) {
        const size_t table = append_tables[i];
        if (!append_window[table].capacity) continue;
        if (owner_table(p, c, table).data != sparse_before[table].array.data)
            return false;
    }
    for (size_t i = 0; i < append_table_count; ++i) {
        const size_t table = append_tables[i];
        const size_t capacity = append_window[table].capacity;
        if (!capacity) continue;
        const size_t mask = native_page - 1;
        const size_t first_page = append_window[table].start ? native_page : 0;
        const SparseBefore *before = &sparse_before[table];
        const size_t prefix = (size_t)before->array.len * (size_t)before->width;
        uint8_t *at = before->array.data + ((prefix + mask) & ~mask);
        const size_t file = append_window[table].file_base + first_page;
        if (mmap(at, capacity - first_page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_FIXED,
                 append_fd, (off_t)file) != at)
            return false;
    }
    return true;
}

static void cli_pair_continue(int64_t base, GRef p, GRef c, bool is_prepare) {
    if (!cli_pair_selected(is_prepare)) return;
    if (!cli_pair_private_appends(p, c)) {
        fputs("LIVE_CLI_UNAVAILABLE private-views\n", stderr);
        return;
    }
    fprintf(stderr, "LIVE_CLI_FROM %s %" PRIu64 "\n",
            is_prepare ? "prepare" : "complete", first_delta_ns());
    owned_side = -1;
    owned = NULL;
    prepare_ordered_tape = NULL;
    track_expansion_clones = false;
    expansion_trial_tape = NULL;
    native_shared = NULL;
    prepare_inputs = NULL;
    prepare_donor = false;
    prepare_root_watching = false;
    prepare_root_mode = PREPARE_ROOT_NONE;
    sibling_peer = sibling_peer_consumer = false;
    owner_stop();
    first_cli_run(base, p, c);
}
