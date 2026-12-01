static bool inherited_active(GRef p, GRef c, int64_t function);

static bool replay_local_declaration(int64_t base, GRef p, GRef c, int64_t peer,
                                     const OwnerView *view, const int64_t *row, const int64_t *key) {
    if (replaying_local_owner || row[7] != 2 || key[0] != STABLE_DECLARE) return false;
    const int64_t function = key[1];
    if (function < 0 || function >= receipt_node_limit || function == peer ||
        function >= view->nodes.len || !receipt_shape(base, p, c, function)) return false;
    const g_t17 target = look_node((DeltaProgram *)g_address(p), function);
    if ((target.f1 & 384) || target.f8 < 0 || inherited_active(p, c, function)) return false;
    const int64_t diagnostics = owner_table(p, c, T_P_diagnostics).len;
    const int64_t frames = owner_table(p, c, T_C_need_frames).len;
    const uint64_t start = delta_ns();
    replaying_local_owner = true;
    g_fn145270(base + 2, p, c, function);
    replaying_local_owner = false;
    set_receipt_limits(peer);
    const int64_t added = owner_table(p, c, T_P_diagnostics).len - diagnostics;
    fprintf(stderr, "LIVE_PEER_REPLAY_DECLARATION %" PRId64 " %" PRId64 " %" PRId64
            " %" PRId64 " %" PRIu64 "\n", peer, function,
            owner_table(p, c, T_C_need_frames).len - frames, added, delta_ns() - start);
    return !added && (look_node((DeltaProgram *)g_address(p), function).f1 & emitter_checked);
}
