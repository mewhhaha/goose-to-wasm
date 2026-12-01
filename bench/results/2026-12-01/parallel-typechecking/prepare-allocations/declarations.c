/* Pair declarations attached to post-launch nodes already identified by
 * the ownership tapes. Keep the coordinator's existing declarations. */
static void mapped_declaration_aliases(GRef p, GRef c) {
    OwnedMap *nm = &native_maps[O_NODES];
    OwnedMap *sm = &native_maps[O_SYMBOLS], *sc = &native_maps[O_SCOPES];
    OwnerRows nodes = owner_table(p, c, T_P_nodes);
    OwnerRows symbols = owner_table(p, c, T_P_symbols);
    OwnerRows scopes = owner_table(p, c, T_C_scopes);
    LiveAppends work_node = live_appends(T_P_nodes);
    LiveAppends work_sym = live_appends(T_P_symbols);
    LiveAppends work_scope = live_appends(T_C_scopes);
    bool *symbol_usage = live_prior_usage(sm), *scope_usage = live_prior_usage(sc);
    for (int64_t slot = work_sym.first; slot < work_sym.len; ++slot) {
        if (sm->alias[slot - sm->first] >= 0) continue;
        const uint8_t *worker = live_append(work_sym, slot);
        int64_t raw = cell64(worker, 16), node = raw;
        if (raw < nm->first || !live_predecessor_id(nm, &node)) continue;
        const uint8_t *wn = live_append(work_node, raw);
        const uint8_t *on = owner_row(nodes, node, 64);
        int64_t canonical = cell32(on, 52);
        int32_t kind = cell32(wn, 16);
        if ((kind != 10 && kind != 4 && kind != NK_BINDING) ||
            canonical < sm->first || canonical >= sm->plen ||
            symbol_usage[canonical - sm->first] || cell32(wn, 52) != slot ||
            kind != cell32(on, 16) ||
            !known_id_equal(O_TOKENS, cell32(wn, 20), cell32(on, 20)))
            continue;
        const uint8_t *ordered = owner_row(symbols, canonical, 112);
        if (!same_declaration(worker, ordered, (uint32_t)node)) continue;
        DeclarationScopePair path[64];
        size_t count = 0;
        if (!lexical_scope_path(work_scope, scopes, scope_usage, cell64(worker, 24),
                                cell64(ordered, 24), path, &count))
            continue;
        while (count) {
            DeclarationScopePair pair = path[--count];
            live_alias(sc, scope_usage, pair.worker, pair.prior);
        }
        SPARSE_REQUIRE(live_alias(sm, symbol_usage, slot, canonical));
        fprintf(stderr, "LIVE_PREP_MAPPED_DECL %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                raw, node, slot, canonical);
    }
    free(scope_usage);
    free(symbol_usage);
}
