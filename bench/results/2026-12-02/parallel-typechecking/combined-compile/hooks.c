/* Each fork writes its own tape. The ordered coordinator records both
 * overlapping prefixes and ignores closes for frames that predate a tape. */
static bool pair_frame_present(int64_t tag, int64_t fn) {
    if (tag & 1) return true;
    const OwnedTape *t = prepare_ordered_tape ? prepare_ordered_tape :
        owned_side < 0 ? NULL : &owned->side[owned_side];
    if (!t || !t->depth) return false;
    const OwnedEvent *e = &t->events[t->stack[t->depth-1]];
    return tag == e->category + 1 &&
           ((tag != 2 && tag != 10 && tag != 12) || e->function == fn);
}

static bool first_frame_present(int64_t tag, int64_t fn) {
    if (tag & 1) return true;
    const first_OwnedTape *t = first_prepare_ordered_tape ? first_prepare_ordered_tape :
        first_owned_side < 0 ? NULL : &first_owned->side[first_owned_side];
    if (!t || !t->depth) return false;
    const first_OwnedEvent *e = &t->events[t->stack[t->depth-1]];
    return tag == e->category + 1 &&
           ((tag != 2 && tag != 10 && tag != 12) || e->function == fn);
}

static int native_owner_frame_fast(int64_t tag, int64_t fn, GRef c) {
    if (!combined_enabled || delta_child) return pair_native_owner_frame_fast(tag, fn, c);
    if (first_delta_child) return first_native_owner_frame_fast(tag, fn, c);
    if (pair_gt_owner_active() && pair_frame_present(tag, fn))
        SPARSE_REQUIRE(pair_native_owner_frame_fast(tag, fn, c));
    if (first_gt_owner_active() && first_frame_present(tag, fn))
        SPARSE_REQUIRE(first_native_owner_frame_fast(tag, fn, c));
    return true;
}

uint8_t gt_owner_active(void) {
    if (!combined_enabled || delta_child) return pair_gt_owner_active();
    if (first_delta_child) return first_gt_owner_active();
    return pair_gt_owner_active() || first_gt_owner_active();
}

void gt_owner_call(int64_t node, int64_t original, int64_t target, int64_t token, int64_t frame,
                   int64_t before, int64_t after, uint8_t checked) {
    if (first_delta_child) {
        first_gt_owner_call(node, original, target, token, frame, before, after, checked);
        return;
    }
    if (pair_gt_owner_active())
        pair_gt_owner_call(node, original, target, token, frame, before, after, checked);
}

void gt_owner_event(int64_t tag, int64_t fn, int64_t token,
                    int64_t nodes, int64_t types, int64_t symbols, int64_t scopes,
                    int64_t tokens, int64_t text, int64_t effects, int64_t frames,
                    int64_t specs, int64_t bindings, int64_t operations, int64_t roots,
                    int64_t return_roots, int64_t variables, int64_t integer_work,
                    int64_t binding_work, int64_t interval_work, int64_t syntax_nodes,
                    int64_t environments, int64_t node_extras, int64_t need_edges, int64_t flow) {
    if (first_delta_child) {
        first_gt_owner_event(tag, fn, token, nodes, types, symbols, scopes, tokens,
                             text, effects, frames, specs, bindings, operations, roots,
                             return_roots, variables, integer_work, binding_work, interval_work,
                             syntax_nodes, environments, node_extras, need_edges, flow);
        return;
    }
    if (combined_enabled && !delta_child) abort(); /* The coordinator requires the fast hooks. */
    pair_gt_owner_event(tag, fn, token, nodes, types, symbols, scopes, tokens,
                        text, effects, frames, specs, bindings, operations, roots,
                        return_roots, variables, integer_work, binding_work, interval_work,
                        syntax_nodes, environments, node_extras, need_edges, flow);
}

static bool combined_track_expansions(void) {
    return track_expansion_clones || first_track_expansion_clones;
}

static void record_expansion_clone(int64_t node) {
    if (!delta_child && first_track_expansion_clones) first_record_expansion_clone(node);
    if (!first_delta_child && track_expansion_clones) pair_record_expansion_clone(node);
}

static void combined_forget_compile(void) {
    for (size_t i = 0; i < O_COUNT; ++i) {
        free(combined_compile_map[i].alias);
        combined_compile_map[i].alias = NULL;
    }
    free(combined_compile_tape);
    combined_compile_tape = NULL;
}

static void combined_keep_compile(GRef program, GRef checker, const first_OwnedTape *work) {
    assert(!combined_compile_tape);
    OwnedTape *keep = calloc(1, sizeof *keep);
    assert(keep);
    _Static_assert(sizeof keep->events[0] == sizeof work->events[0], "checker tape event layout");
    keep->count = work->count;
    memcpy(keep->events, work->events, (size_t)keep->count * sizeof keep->events[0]);
    for (int32_t i = 0; i < keep->count; ++i)
        keep->events[i].function = first_live_node_id(first_O_NODES, keep->events[i].function);
    const OwnerView view = sibling_owner_view(program, checker);
    keep->key_count = owner_keys(&view, owned->base, keep->keys);
    for (size_t i = 0; i < O_COUNT; ++i) {
        first_OwnedMap *source = &first_native_maps[i];
        combined_compile_map[i] = (OwnedMap){source->first, source->wlen, source->plen, source->alias};
        source->alias = NULL;
    }
    combined_compile_tape = keep;
    assert(atexit(combined_forget_compile) == 0);
    fprintf(stderr, "LIVE_COMBINED_OWNERSHIP_FORWARDED %d %zu\n", keep->count, keep->key_count);
}

static void combined_forward_compile(GRef program, GRef checker) {
    if (!owned || owned_side != PREDECESSOR || !track_expansion_clones) return;
    OwnedTape *ordered = &owned->side[PREDECESSOR];
    const first_OwnedTape *work = &first_owned->side[first_WORKER];
    const first_OwnedTape *prior = &first_owned->side[first_PREDECESSOR];
    const size_t before = ordered->expansion_count;
    const size_t limit = sizeof ordered->expansion_clones / sizeof ordered->expansion_clones[0];
    const int64_t count = ((DeltaChecker *)g_address(checker))->C_expansion_nodes -
                          sparse_c.C_expansion_nodes;
    if (count < 0 || count > (int64_t)limit) return;
    if ((uint64_t)count > before + work->expansion_count) return;

    for (size_t i = 0; i < work->expansion_count; ++i) {
        const int64_t mapped = first_live_node_id(first_O_NODES, work->expansion_clones[i]);
        if (mapped < 0 || mapped > UINT32_MAX) return;
        if (first_expansion_charged(prior, mapped)) continue;
        if (mapped < owned->base[O_NODES] || ordered->expansion_count == limit) return;
        ordered->expansion_clones[ordered->expansion_count++] = (uint32_t)mapped;
    }
    qsort(ordered->expansion_clones, ordered->expansion_count,
          sizeof ordered->expansion_clones[0], compare_expansion_node);
    fprintf(stderr, "LIVE_COMBINED_EXPANSION_FORWARDED %zu %" PRId64 "\n",
            ordered->expansion_count - before, count);
    combined_keep_compile(program, checker, work);
}

static int64_t lease_begin_native(int64_t base, GRef p, GRef c, int64_t node,
                                  int64_t target, LeaseCheck check) {
    if (first_delta_child) return 0;
    if (!delta_child && (node == 9603 || node == 9854) &&
        combined_first_getenv("GOOSE_LEASE_LOOKAHEAD")) {
        combined_enabled = true;
        int64_t result = first_lookahead(base, p, c, node, target, check);
        if (result) return result;
    }
    return pair_lease_begin_native(base, p, c, node, target, check);
}
