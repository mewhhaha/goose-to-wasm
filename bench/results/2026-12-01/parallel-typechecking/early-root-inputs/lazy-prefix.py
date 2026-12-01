#!/usr/bin/env python3
"""Share an unresolved immutable prefix until a checker operation needs its rows."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    if source.count(needle) != 1:
        raise ValueError(f'expected one match for {needle}')
    source = source.replace(needle, replacement)


replace('static void pull_prepare_prefix(GRef c, int64_t value);',
        '''static void pull_prepare_prefix(GRef c, int64_t value);
static bool lazy_prepare_copies;
static void check_lazy_prepare_head(GRef c, int64_t value);''')
replace('if (g_s8110 == -3322) pull_prepare_prefix(g_s8109, g_s8110);',
        '''if (g_s8110 == -3322) pull_prepare_prefix(g_s8109, g_s8110);
else if (lazy_prepare_copies) check_lazy_prepare_head(g_s8109, g_s8110);''')

replace('''G_L52364 g_t0 g_fn52364(int64_t g_base,g_t1515 g_s8118,g_t5 g_s8119,g_t5 g_s8120) {
{''',
        '''static bool share_lazy_prepare_head(int64_t base, GRef c, int64_t dest, int64_t source);
G_L52364 g_t0 g_fn52364(int64_t g_base,g_t1515 g_s8118,g_t5 g_s8119,g_t5 g_s8120) {
if (lazy_prepare_copies && share_lazy_prepare_head(g_base, g_s8118, g_s8119, g_s8120)) return;
{''')

replace('static int64_t prepare_add_root_head(int64_t base, GRef c, int64_t value) {',
        r'''static uint64_t lazy_prepare_first_copy;
static size_t lazy_prepare_copy_count;

static bool share_lazy_prepare_head(int64_t base, GRef c, int64_t dest, int64_t source) {
    if (installed_prepare_prefix || prepare_donor || owned_side != WORKER ||
        stream_stage != 1 || prepare_symbol_prefix < 0 || dest < 0)
        return false;
    const int64_t future_head = prepare_symbol_prefix + PREFIX_LENGTH - 1;
    if (source == -3322) {
        if (prepare_old_scope_active()) return false;
        SPARSE_REQUIRE(prepare_root_head(c, source) == prepare_symbol_base);
    } else if (!lazy_prepare_copy_count || prepare_root_head(c, source) != future_head) {
        return false;
    }
    if (prepare_root_head(c, dest) >= 0) return false;
    if (!lazy_prepare_copy_count) lazy_prepare_first_copy = delta_ns();
    ++lazy_prepare_copy_count;
    // The existing reservation guarantees the final head's identity.
    // Only an empty destination can copy it without following any rows.
    g_fn52196(base, c, dest, future_head);
    return true;
}

static void check_lazy_prepare_head(GRef c, int64_t value) {
    if (!lazy_prepare_copy_count || installed_prepare_prefix) return;
    const int64_t head = prepare_root_head(c, value);
    if (head < prepare_symbol_prefix || head >= prepare_symbol_prefix + PREFIX_LENGTH)
        return;
    SPARSE_REQUIRE(!prepare_old_scope_active());
    const DeltaChecker *checker = (const DeltaChecker *)g_address(c);
    fprintf(stderr, "LIVE_LAZY_PREFIX_READ %" PRId64 " %" PRId64 "\n",
            checker->C_function_node, value);
    pull_prepare_prefix(c, -3322);
}

static int64_t prepare_add_root_head(int64_t base, GRef c, int64_t value) {''')
replace('    uint64_t demand = delta_ns();\n\n    if (predict_prepare_prefix) {',
        r'''    uint64_t demand = delta_ns();
    if (lazy_prepare_copies)
        fprintf(stderr, "LIVE_LAZY_PREFIX_COPY %zu %" PRIu64 "\n",
                lazy_prepare_copy_count,
                lazy_prepare_copy_count ? demand - lazy_prepare_first_copy : 0);

    if (predict_prepare_prefix) {''')

replace('''    prepare_body_root_boundary(c, tag, fn, after);
    if (!prepare_root_watching''',
        '''    prepare_body_root_boundary(c, tag, fn, after);
    if (lazy_prepare_copies && after && tag == 2 && fn == checkpoint_stop)
        pull_prepare_prefix(c, -3322);
    if (!prepare_root_watching''')
replace('    defer_prepare_root_adds = getenv("GOOSE_NATIVE_DEFER_PREPARE_ROOT_ADDS") != NULL;',
        '''    defer_prepare_root_adds = getenv("GOOSE_NATIVE_DEFER_PREPARE_ROOT_ADDS") != NULL;
    lazy_prepare_copies = getenv("GOOSE_NATIVE_LAZY_PREPARE_COPIES") != NULL;
    SPARSE_REQUIRE(!lazy_prepare_copies || (three_checkpoints && deferred_prepare_prefix &&
                   !predict_prepare_prefix && !defer_prepare_root_adds && !prepare_root_watching));''')
args.output.write_text(source)
