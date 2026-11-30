#!/usr/bin/env python3
"""Extend existing lookup indexes when the handoff only appends keys."""
from pathlib import Path

HERE = Path(__file__).resolve().parent


def update(file, edits):
    path = HERE / file
    source = path.read_text()
    for old, new in edits:
        assert source.count(old) == 1, (file, old, source.count(old))
        source = source.replace(old, new, 1)
    path.write_text(source)


update("build-state.py", [
    ("static bool pack_live_nodes;\\nstatic int install_mode;",
     "static bool pack_live_nodes;\\nstatic bool fast_state;\\nstatic int install_mode;"),
    ('    const char *mode = getenv("GOOSE_NATIVE_STATE");',
     '    fast_state = getenv("GOOSE_NATIVE_STATE_FAST") != NULL;\n    const char *mode = getenv("GOOSE_NATIVE_STATE");'),
])
update("state-core.c", [
    ("    size_t reused_edges;", "    size_t reused_edges;\n"
     "    bool changed_names, changed_type_keys, changed_extra_keys;\n"
     "    unsigned extended_indexes;"),
    ("                memcpy(target + at, changed + at, field);", """                if (memcmp(target + at, changed + at, field)) {
                    if ((table == T_P_symbols && (at == 0 || at == 24)) ||
                        (table == T_P_tokens && at == 16)) state.changed_names = true;
                    if (table == T_P_types && (at == 0 || at == 8 || at == 16 ||
                                              at == 24 || at == 40)) state.changed_type_keys = true;
                    if (table == T_P_node_extras && at == 0) state.changed_extra_keys = true;
                }
                memcpy(target + at, changed + at, field);"""),
])
update("state-indexes.c", [
    ("""    StateRows index = state_size(T_C_name_table, 4, cap);
    StateRows scopes = state_size(T_C_link_scopes, 4, max + 1);
    StateRows hashes = state_size(T_C_name_hashes, 4, max + 1);
    memset(index.data, 0xff, (size_t)cap * 4);
    memset(scopes.data, 0xff, (size_t)scopes.len * 4);
    memset(hashes.data, 0, (size_t)hashes.len * 4);
    for (int64_t i = 0; i < count; i++) {""",
     """    StateRows index = state_size(T_C_name_table, 4, cap);
    StateRows scopes = state_size(T_C_link_scopes, 4, max + 1);
    StateRows hashes = state_size(T_C_name_hashes, 4, max + 1);
    bool extend = fast_state && !state.changed_names && cap == state.before[T_C_name_table].len;
    int64_t first_scope = extend ? state.before[T_C_link_scopes].len : 0;
    int64_t first_hash = extend ? state.before[T_C_name_hashes].len : 0;
    if (!extend) memset(index.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 1;
    memset(scopes.data + (size_t)first_scope * 4, 0xff, (size_t)(scopes.len - first_scope) * 4);
    memset(hashes.data + (size_t)first_hash * 4, 0, (size_t)(hashes.len - first_hash) * 4);
    for (int64_t i = extend ? prior.len : 0; i < count; i++) {"""),
    ("""    StateRows links = state_size(T_P_type_links, 16, types.len);
    memset(index.data, 0xff, (size_t)cap * 16);
    for (int64_t i = 0; i < types.len; i++) {""",
     """    StateRows links = state_size(T_P_type_links, 16, types.len);
    bool extend = fast_state && !state.changed_type_keys &&
                  cap == state.before[T_P_type_buckets].len &&
                  p->P_type_indexed == state.before[T_P_type_links].len;
    if (!extend) memset(index.data, 0xff, (size_t)cap * 16);
    else state.extended_indexes |= 2;
    for (int64_t i = extend ? p->P_type_indexed : 0; i < types.len; i++) {"""),
    ("""    while (cap <= 2 * specs.len) cap *= 2;
    for (int64_t i = 0; i < specs.len; i++) {""",
     """    while (cap <= 2 * specs.len) cap *= 2;
    bool extend = fast_state && cap == state.before[T_C_spec_hash_table].len;
    int64_t start = extend ? state.before[T_C_specializations].len : 0;
    for (int64_t i = start; i < specs.len; i++) {"""),
    ("""    memset(hash.data, 0xff, (size_t)cap * 4);
    memset(owners.data, 0xff, (size_t)len * 16);
    for (int64_t i = 0; i < specs.len; i++) {""",
     """    int64_t first = extend ? state.before[T_C_specialization_rows].len : 0;
    if (!extend) memset(hash.data, 0xff, (size_t)cap * 4);
    else state.extended_indexes |= 4;
    memset(owners.data + (size_t)first * 16, 0xff, (size_t)(len - first) * 16);
    for (int64_t i = start; i < specs.len; i++) {"""),
    ("""    int64_t neg = 0;
    for (int64_t i = 0; i < extras.len; i++) {""",
     """    bool extend = fast_state && !state.changed_extra_keys;
    int64_t start = extend ? state.before[T_P_node_extras].len : 0;
    int64_t neg = extend ? p->P_node_extra_neg : 0;
    for (int64_t i = start; i < extras.len; i++) {"""),
    ("""    memset(dest.data, 0, (size_t)direct * 4);
    memset(hashed.data, 0, (size_t)cap * 4);
    for (int64_t i = 0; i < extras.len; i++) {
        int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key >= 0) {
            SPARSE_REQUIRE(!cell32(dest.data, (size_t)key * 4));""",
     """    int64_t old_direct = extend ? state.before[T_P_node_extra_direct].len : 0;
    memset(dest.data + (size_t)old_direct * 4, 0, (size_t)(direct - old_direct) * 4);
    bool extend_hash = extend && cap == state.before[T_P_node_extra_slots].len;
    if (!extend_hash) memset(hashed.data, 0, (size_t)cap * 4);
    if (extend) state.extended_indexes |= 8;
    for (int64_t i = extend_hash ? start : 0; i < extras.len; i++) {
        int64_t key = cell32(extras.data + (size_t)i * 32, 0);
        if (key >= 0) {
            if (i < start) continue;
            SPARSE_REQUIRE(!cell32(dest.data, (size_t)key * 4));"""),
])
update("state-edges.c", [
    ("""    for (int64_t fn = 0; fn < lists.len; fn++) {
        const uint8_t *list = lists.data + (size_t)fn * 20;""",
     """    StateRows frames = state_view(T_C_checking);
    int64_t limit = fast_state ? c->C_checking_count : lists.len;
    if (fast_state) {
        SPARSE_REQUIRE(limit <= frames.len);
        state.extended_indexes |= 16;
    }
    for (int64_t i = 0; i < limit; i++) {
        int64_t fn = fast_state ? cell64(frames.data, (size_t)i * 8) : i;
        if (fn < 0 || fn >= lists.len) continue;
        const uint8_t *list = lists.data + (size_t)fn * 20;"""),
])
update("state-join.c", [
    ('    fprintf(stderr, "LIVE_STATE_PROJECT ', '    if (fast_state) fprintf(stderr, "LIVE_STATE_FAST %u\\n", state.extended_indexes);\n'
     '    fprintf(stderr, "LIVE_STATE_PROJECT '),
])
