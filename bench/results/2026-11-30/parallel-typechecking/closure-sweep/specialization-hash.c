/* The checker hashes the binding identities in their current ID space. */
static uint64_t state_check_type_hash(bool worker, int64_t id, unsigned depth) {
    if (id < 0) return UINT64_C(0x9e3779b97f4a7c15);
    SPARSE_REQUIRE(depth < 64);
    OwnerRows prior = state.before[T_P_types];
    const uint8_t *row = worker ?
        state_worker_row(T_P_types, id, id < prior.len ? owner_row(prior, id, 173) : NULL) :
        state_row(T_P_types, id, 173);
    SPARSE_REQUIRE(row != NULL);
    int64_t kind = cell64(row, 0);
    uint64_t h = ((uint64_t)kind * UINT64_C(11400714819323198485)) ^
                 ((uint64_t)cell64(row, 40) * UINT64_C(14029467366897019727));
    h = (h ^ (uint64_t)cell64(row, 80) ^ ((uint64_t)cell64(row, 104) << 16) ^
         ((uint64_t)cell64(row, 112) << 24)) * UINT64_C(1099511628211);
    if (kind == 3 || kind == 4) h ^= (uint64_t)cell64(row, 16) * UINT64_C(2654435761);
    else if (kind >= 8 && kind <= 11) h ^= (uint64_t)cell64(row, 24) * UINT64_C(2654435761);
    else if (kind == 5 || kind == 6 || kind == 7) {
        h ^= (uint64_t)cell64(row, 16) ^ ((uint64_t)cell64(row, 72) << 32) ^
             ((uint64_t)cell64(row, 88) << 8);
        h = h * UINT64_C(1099511628211) ^ state_check_type_hash(worker, cell64(row, 8), depth + 1);
    }
    return h ^ (h >> 29);
}

static uint64_t state_binding_hash(const uint8_t *spec, bool worker, bool include_param) {
    int64_t original = cell64(spec, 0), start = cell64(spec, 16), count = cell64(spec, 24);
    uint64_t h = (uint64_t)original * UINT64_C(11400714819323198485) ^
                 (uint64_t)count * UINT64_C(14029467366897019727);
    LiveAppends work_bindings = live_appends(T_C_bindings);
    for (int64_t i = 0; i < count; i++) {
        const uint8_t *b = worker ? live_append(work_bindings, start + i) :
                                   state_row(T_C_bindings, start + i, 25);
        if (include_param) {
            h = (h ^ ((uint64_t)cell64(b, 0) * UINT64_C(2654435761)) ^
                 (uint64_t)(b[24] != 0)) * UINT64_C(1099511628211);
        }
        h = (h ^ state_check_type_hash(worker, cell64(b, 8), 0)) * UINT64_C(1099511628211);
    }
    return h ^ (h >> 31);
}

static void state_rehash_specializations(void) {
    LiveAppends work = live_appends(T_C_specializations);
    int64_t prior = state.before[T_C_specializations].len;
    size_t changed = 0;
    for (int64_t i = work.first; i < work.len; i++) {
        int64_t id = live_node_id(O_SPECS, i);
        if (id < prior) continue;
        const uint8_t *saved = live_append(work, i);
        uint8_t *projected = state_row(T_C_specializations, id, 56);
        int32_t kind = cell32(state_row(T_P_nodes, cell64(projected, 0), 64), 16);
        bool include_param = kind != 5 && kind != 7;
        uint64_t old_hash = state_binding_hash(saved, true, include_param);
        uint64_t new_hash = state_binding_hash(projected, false, include_param);
        if (old_hash == new_hash) continue;
        if (old_hash != (uint64_t)cell64(saved, 32)) {
            fprintf(stderr, "LIVE_SPEC_HASH_CONTEXT %" PRId64 " %" PRId32 "\n", id, kind);
            abort();
        }
        live_set_word(projected, 32, (int64_t)new_hash);
        changed++;
    }
    if (changed) fprintf(stderr, "LIVE_SPEC_REHASH %zu\n", changed);
}
