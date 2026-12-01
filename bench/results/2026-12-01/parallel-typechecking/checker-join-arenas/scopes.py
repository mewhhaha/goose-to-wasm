#!/usr/bin/env python3
"""Avoid unchanged scope-name reindexing and schedule independent scope rows."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.read_text()

    def update(before, after):
        nonlocal source
        assert source.count(before) == 1, before
        source = source.replace(before, after)

    update('static void state_scope_names(uint8_t *row) {', '''static int64_t stable_scope_tokens, stable_scope_symbols;

static void identify_stable_scope_names(void) {
    stable_scope_tokens = stable_scope_symbols = 0;
    if (!getenv("GOOSE_JOIN_STABLE_SCOPE_NAMES") || native_shared->tables[T_P_tokens].count)
        return;

    // These token rows retain both their ID and their name-index column.
    const OwnedMap *tokens = &native_maps[O_TOKENS];
    stable_scope_tokens = tokens->first;
    SPARSE_REQUIRE(stable_scope_tokens <= state.before[T_P_tokens].len);
    const SparseDiff *symbols = &native_shared->tables[T_P_symbols];
    SPARSE_REQUIRE(symbols->width == 112);
    stable_scope_symbols = sparse_before[T_P_symbols].array.len;
    if (stable_scope_symbols > state.before[T_P_symbols].len)
        stable_scope_symbols = state.before[T_P_symbols].len;
    const uint8_t *record = native_shared->data + symbols->mutations;
    for (int64_t i = 0; i < symbols->count; ++i, record += 4 + 2 * 112) {
        uint32_t slot = (uint32_t)cell32(record, 0);
        if (slot < stable_scope_symbols && cell64(record, 4) != cell64(record, 4 + 112))
            stable_scope_symbols = slot;
    }
    fprintf(stderr, "LIVE_STABLE_SCOPE_PREFIX %" PRId64 " %" PRId64 "\\n",
            stable_scope_symbols, stable_scope_tokens);
}

static void state_scope_names(uint8_t *row) {''')
    update('''        OwnerRows syms = state.before[T_P_symbols], tokens = state.before[T_P_tokens];
        const uint8_t *s = state_worker_row(T_P_symbols, local,''', '''        OwnerRows syms = state.before[T_P_symbols], tokens = state.before[T_P_tokens];
        if (local < stable_scope_symbols) {
            int64_t token = cell64(owner_row(syms, local, 112), 0);
            if (token >= 0 && token < stable_scope_tokens) continue;
        }
        const uint8_t *s = state_worker_row(T_P_symbols, local,''')
    update('''        int64_t id = cell64(s, 0);
        const uint8_t *t = state_worker_row(T_P_tokens, id,''', '''        int64_t id = cell64(s, 0);
        if (id >= 0 && id < stable_scope_tokens) continue;
        const uint8_t *t = state_worker_row(T_P_tokens, id,''')
    update('''    state_token_columns();
    merge_part("token_columns", -1, &segment);''', '''    state_token_columns();
    identify_stable_scope_names();
    merge_part("token_columns", -1, &segment);''')

    update('static bool profile_state_parts;', '''static void *apply_scope_rows(void *arg) {
    state_apply_plain(arg);
    return NULL;
}
static bool profile_state_parts;''')
    update('''    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++) {
        if (parallel_apply && concurrent_table(domains[i].table)) continue;
        state_merge_plain(domains[i].table, domains[i].domain);
        merge_part("rows", domains[i].table, &segment);
    }''', '''    bool scope_started = false;
    PlainPlan scopes = {0};
    pthread_t scope_writer;
    bool separate_scopes = p->P_jobs > 3 && parallel_apply &&
                           getenv("GOOSE_JOIN_SCOPE_WRITER");
    for (size_t i = 0; i < sizeof domains / sizeof *domains; i++) {
        int table = domains[i].table;
        if (parallel_apply && concurrent_table(table)) continue;
        if (table == T_C_scopes && separate_scopes) {
            // Stable tokens and the symbol table's row edits are complete.
            // Reserve the scope array here, so the writer only mutates bytes.
            scopes = state_prepare_plain(table, domains[i].domain);
            if (scopes.out.width) {
                scope_started = pthread_create(&scope_writer, NULL, apply_scope_rows, &scopes) == 0;
                if (!scope_started) state_apply_plain(&scopes);
            }
        } else state_merge_plain(table, domains[i].domain);
        merge_part("rows", table, &segment);
    }''')
    update('''    state_scope_count();
    merge_part("scope_count", -1, &segment);''', '''    if (scope_started) {
        SPARSE_REQUIRE(pthread_join(scope_writer, NULL) == 0);
        merge_part("wait_scopes", -1, &segment);
        fprintf(stderr, "LIVE_SCOPE_WRITER %d\\n", stream_stage);
    }
    state_scope_count();
    merge_part("scope_count", -1, &segment);''')
    args.output.write_text(source)


if __name__ == '__main__':
    main()
