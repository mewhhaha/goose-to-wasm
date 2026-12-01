#!/usr/bin/env python3
"""Allow duplicate-free root additions before the dependency's full list is ready."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


start = ('G_L52267 g_t0 g_fn52267(int64_t g_base,g_t1515 g_s8114,g_t5 g_s8115,'
         'g_t5 g_s8116,g_t5 g_s8117) {')
i = source.index(start)
old = 'g_v2=g_fn52141(g_base+0,g_v0,g_v1);'
j = source.index(old, i)
source = (source[:i] + 'static int64_t prepare_add_root_head(int64_t base, GRef c, int64_t value);\n' +
          source[i:j] +
          'g_v2=g_v1 == -3322 ? prepare_add_root_head(g_base,g_v0,g_v1) : g_fn52141(g_base,g_v0,g_v1);' +
          source[j+len(old):])
replace('static bool predict_prepare_prefix;',
        '''static bool predict_prepare_prefix, defer_prepare_root_adds;
static uint64_t prepare_first_pending_add;''')
replace('static void pull_prepare_prefix(GRef c, int64_t value) {',
        '''static bool prepare_old_scope_active(void) {
    for (size_t i = 0; i < prepare_body_root_count; ++i)
        if (prepare_body_roots[i].active) return true;
    return false;
}

static int64_t prepare_add_root_head(int64_t base, GRef c, int64_t value) {
    if (defer_prepare_root_adds && !prepare_donor && owned_side == WORKER &&
        stream_stage == 1 && !installed_prepare_prefix && prepare_symbol_prefix >= 0) {
        if (!prepare_first_pending_add && !prepare_old_scope_active())
            prepare_first_pending_add = delta_ns();
        return prepare_root_head(c, value);
    }
    return g_fn52141(base, c, value);
}

static void pull_prepare_prefix(GRef c, int64_t value) {''')
replace('''    for (size_t i = 0; i < prepare_body_root_count; ++i)
        if (prepare_body_roots[i].active) return;

    if (predict_prepare_prefix)''', '''    if (prepare_old_scope_active()) return;
    uint64_t demand = delta_ns();

    if (predict_prepare_prefix)''')
replace('''    SPARSE_REQUIRE(prepare_root_head(c, value) == prepare_symbol_base);
    OwnerRows rows = prepare_roots(c);
    int64_t at = prepare_symbol_base;''', '''    OwnerRows rows = prepare_roots(c);
    int64_t pending = prepare_root_head(c, value);
    int64_t first_pending = -1;
    size_t pending_count = 0;
    while (pending != prepare_symbol_base) {
        SPARSE_REQUIRE(defer_prepare_root_adds && pending >= prepare_symbol_prefix + PREFIX_LENGTH &&
                       pending < rows.len);
        const uint8_t *row = owner_row(rows, pending, 16);
        SPARSE_REQUIRE(cell32(row, 0) == value);
        if (cell32(row, 8) == 1) {
            for (size_t i = 0; i < PREFIX_LENGTH; ++i) {
                if (prefix[i] != cell32(row, 4)) continue;
                fprintf(stderr, "LIVE_PREP_PENDING_DUPLICATE %d\\n", cell32(row, 4));
                _exit(86);
            }
        }
        first_pending = pending;
        pending = cell32(row, 12);
        SPARSE_REQUIRE(pending < first_pending);
        ++pending_count;
    }
    int64_t at = prepare_symbol_base;''')
replace('''    OwnerRows heads = owner_rows(delta_ref(NULL, g_address(c), T_C_root_symbols));
    state_put32((uint8_t *)owner_row(heads, -value - 1, 4), 0, at);
    installed_prepare_prefix = true;''', '''    if (first_pending >= 0) {
        state_put32((uint8_t *)owner_row(rows, first_pending, 16), 12, at);
    } else {
        OwnerRows heads = owner_rows(delta_ref(NULL, g_address(c), T_C_root_symbols));
        state_put32((uint8_t *)owner_row(heads, -value - 1, 4), 0, at);
    }
    if (defer_prepare_root_adds)
        fprintf(stderr, "LIVE_PREP_PENDING_ADDS %zu %" PRIu64 "\\n", pending_count,
                prepare_first_pending_add ? demand - prepare_first_pending_add : 0);
    installed_prepare_prefix = true;''')
replace('''    predict_prepare_prefix = getenv("GOOSE_NATIVE_PREDICT_PREPARE_PREFIX") != NULL;''',
        '''    predict_prepare_prefix = getenv("GOOSE_NATIVE_PREDICT_PREPARE_PREFIX") != NULL;
    defer_prepare_root_adds = getenv("GOOSE_NATIVE_DEFER_PREPARE_ROOT_ADDS") != NULL;
    SPARSE_REQUIRE(!defer_prepare_root_adds ||
                   (three_checkpoints && deferred_prepare_prefix && !predict_prepare_prefix));''')
replace('''    if (three_checkpoints && checking_prepare) {
        SPARSE_REQUIRE(installed_prepare_prefix);''',
        '''    if (three_checkpoints && checking_prepare) {
        if (defer_prepare_root_adds && !installed_prepare_prefix)
            pull_prepare_prefix(c, -3322);
        SPARSE_REQUIRE(installed_prepare_prefix);''')
args.output.write_text(source)
