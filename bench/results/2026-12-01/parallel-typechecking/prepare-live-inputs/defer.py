#!/usr/bin/env python3
"""Reserve the prefix row IDs at the call and wait only at their first use."""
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


head = 'G_L52141 g_t5 g_fn52141(int64_t g_base,g_t1515 g_s8109,g_t5 g_s8110) {'
replace(head, '''static void pull_prepare_prefix(GRef c, int64_t value);
''' + head + '''
if (g_s8110 == -3322) pull_prepare_prefix(g_s8109, g_s8110);''')
replace('static bool prepare_donor;', '''static bool prepare_donor;
static bool deferred_prepare_prefix, installed_prepare_prefix;''')
replace('''    const int32_t *roots = prefix_roots;
    if (prepare_inputs && !prepare_donor) {''', '''    if (deferred_prepare_prefix) {
        prepare_symbol_base = prepare_root_head(c, -3322);
        prepare_symbol_prefix = prepare_roots(c).len;
        const int64_t end = prepare_symbol_prefix + PREFIX_LENGTH;
        SPARSE_REQUIRE(prepare_symbol_base >= 0 &&
                       prepare_symbol_base < owned->base[O_ROOTS] && end <= INT32_MAX);
        GRef rows = delta_ref(NULL, g_address(c), T_C_roots);
        g_reserve(rows, 3, -1, 0, 16, end);
        g_set_len(rows, 3, -1, 0, end);
        fprintf(stderr, "LIVE_PREP_PREFIX_RESERVE %" PRId64 " %" PRIu64 "\\n",
                prepare_symbol_prefix, delta_ns());
        return;
    }
    const int32_t *roots = prefix_roots;
    if (prepare_inputs && !prepare_donor) {''')
replace('static bool prepare_old_root_node(int64_t id) {', '''static void pull_prepare_prefix(GRef c, int64_t value) {
    if (!deferred_prepare_prefix || prepare_donor || owned_side != WORKER ||
        stream_stage != 1 || installed_prepare_prefix || prepare_symbol_prefix < 0)
        return;
    for (size_t i = 0; i < prepare_body_root_count; ++i)
        if (prepare_body_roots[i].active) return;

    record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                              &prepare_inputs->prefix_published);
    SPARSE_REQUIRE(prepare_root_head(c, value) == prepare_symbol_base);
    OwnerRows rows = prepare_roots(c);
    int64_t at = prepare_symbol_base;
    for (size_t i = 0; i < PREFIX_LENGTH; ++i) {
        const int32_t root = prepare_inputs->prefix[i];
        SPARSE_REQUIRE(root >= 0 && root < owned->base[O_SYMBOLS]);
        const int64_t next = prepare_symbol_prefix + (int64_t)i;
        int32_t row[] = {(int32_t)value, root, 1, (int32_t)at};
        memcpy((uint8_t *)owner_row(rows, next, 16), row, sizeof row);
        at = next;
    }
    OwnerRows heads = owner_rows(delta_ref(NULL, g_address(c), T_C_root_symbols));
    state_put32((uint8_t *)owner_row(heads, -value - 1, 4), 0, at);
    installed_prepare_prefix = true;
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    fprintf(stderr, "LIVE_PREP_PREFIX_FIRST_USE %" PRId64 " %" PRIu64 "\\n",
            checker->C_function_node, delta_ns());
}

static bool prepare_old_root_node(int64_t id) {''')
replace('    load_prepare_body_roots();', '''    deferred_prepare_prefix = getenv("GOOSE_NATIVE_DEFER_PREPARE_PREFIX") != NULL;
    SPARSE_REQUIRE(!deferred_prepare_prefix || prepare_inputs);
    load_prepare_body_roots();''')
replace('    if (donor > 0) {\n        int status;', '''    if (donor > 0) {
        SPARSE_REQUIRE(!deferred_prepare_prefix || installed_prepare_prefix);
        int status;''')
args.output.write_text(source)
